"""Base Handler - Common utilities and state management for all handlers."""
from __future__ import annotations

from typing import Dict, List, Optional

from src.application.daily.pipeline import DailyReportPipeline
from src.application.daily.processor import DailyReportProcessor
from src.application.daily.models import DailyProcessingResult
from src.integrations.telegram.constants import UIState
from src.integrations.telegram.screens import screen_error
from src.services.invite_service import InviteService
from src.services.jira_integration_service import JiraIntegrationService
from src.services.jira_task_matcher import JiraTaskMatcher, MatchResult
from src.services.schedule_service import ScheduleService
from src.services.digest_service import DigestService


class BaseHandler:
    """Base class with shared state and utilities for all handlers.
    
    Provides:
    - FSM state management
    - Active team resolution
    - Common helper methods
    """
    
    def __init__(
        self,
        pipeline: DailyReportPipeline,
        schedule_service: ScheduleService,
        invite_service: InviteService,
        bot_username: str = "YourBot",
        jira_service: Optional[JiraIntegrationService] = None,
        send_func: Optional[callable] = None,
    ):
        self.pipeline = pipeline
        self.schedule_service = schedule_service
        self.invite_service = invite_service
        self.bot_username = bot_username
        self.jira_service = jira_service
        self.send_func = send_func  # Function to send messages: (chat_id, text) -> None
        self.jira_matcher: Optional[JiraTaskMatcher] = None
        self.digest_service: Optional[DigestService] = None
        self.daily_processor: Optional[DailyReportProcessor] = None
        
        # Initialize daily processor if jira_service available
        if self.jira_service:
            self.daily_processor = DailyReportProcessor(jira_service=self.jira_service)
        
        # Shared FSM state storage
        self._pending: Dict[str, Dict] = {}
        self._ui_state: Dict[str, str] = {}
        self._active_team: Dict[str, str] = {}
        self._invite_view: Dict[str, Dict[str, str]] = {}
        self._jira_setup: Dict[str, Dict] = {}
        self._jira_matches: Dict[str, List[MatchResult]] = {}
        self._guided_daily: Dict[str, Dict] = {}  # Guided daily flow state
        self._tg_profile: Dict[str, Dict] = {}  # Telegram profile data cache
    
    # ========================================================================
    # FSM State Management
    # ========================================================================
    def _set_state(self, user_id: str, state: str) -> None:
        self._ui_state[user_id] = state

    def _get_state(self, user_id: str) -> Optional[str]:
        return self._ui_state.get(user_id)
    
    def _clear_state(self, user_id: str) -> None:
        self._ui_state.pop(user_id, None)

    # ========================================================================
    # Active Team Management
    # ========================================================================
    def _set_active_team(self, user_id: str, team_id: Optional[str]) -> None:
        if team_id:
            self._active_team[user_id] = team_id

    def _get_active_team(self, user_id: str) -> Optional[str]:
        """Return cached active team or resolve and cache one."""
        cached = self._active_team.get(user_id)
        if cached:
            return cached
        resolved = self._resolve_user_team(user_id)
        if resolved:
            self._active_team[user_id] = resolved
        return resolved

    def _get_active_lead_team(self, user_id: str) -> Optional[str]:
        """Return active team if user is teamlead there, else fallback to any teamlead team."""
        team_id = self._get_active_team(user_id)
        if team_id and self.schedule_service.is_team_lead(team_id, user_id):
            return team_id
        lead_team = self._resolve_lead_team(user_id)
        if lead_team:
            self._set_active_team(user_id, lead_team)
        return lead_team

    def _resolve_user_team(self, user_id: str) -> Optional[str]:
        """Get first team for user (sorted for determinism)."""
        teams = self.schedule_service.list_user_teams(user_id)
        if not teams:
            return None
        return sorted(teams)[0]

    def _resolve_lead_team(self, user_id: str) -> Optional[str]:
        """Get first teamlead team for user."""
        return self.schedule_service.first_team_for_role(user_id, role="teamlead")

    def _is_teamlead(self, user_id: str) -> bool:
        """Check if user is teamlead in any team."""
        return self._resolve_lead_team(user_id) is not None

    # ========================================================================
    # Helper Methods
    # ========================================================================
    def _with_message_id(self, payload: Dict, message_id: Optional[int]) -> Dict:
        """Add message_id to payload if provided (for editing messages)."""
        if message_id is not None:
            payload["message_id"] = message_id
        return payload

    def _error_response(self, chat_id: int, message: str, message_id: Optional[int] = None) -> Dict:
        """Create an error response."""
        return self._with_message_id(screen_error(chat_id, message), message_id)

    def _get_team_config(self, team_id: str):
        """Get team configuration."""
        return self.schedule_service.get_team_config(team_id)

    def _get_member(self, team_id: str, user_id: str):
        """Get team member by user_id."""
        cfg = self._get_team_config(team_id)
        return next((m for m in cfg.members if m.user_id == user_id), None)

    def _is_jira_connected(self, team_id: str) -> bool:
        """Check if Jira is connected for team."""
        if not self.jira_service:
            return False
        jira_cfg = self.jira_service.get_team_config(team_id)
        return jira_cfg is not None


__all__ = ["BaseHandler"]
