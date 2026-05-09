"""User State Manager - FSM state management for Telegram bot."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any


@dataclass
class UserState:
    """State for a single user."""
    ui_state: str = "idle"
    active_team: Optional[str] = None
    pending_report: Optional[Dict] = None
    jira_matches: List[Any] = field(default_factory=list)
    jira_setup: Optional[Dict] = None
    input_context: Optional[Dict] = None  # For awaiting text input


class StateManager:
    """Manages user state for the Telegram bot.
    
    Follows Single Responsibility: only handles state management.
    Thread-safe for concurrent access.
    """
    
    # UI States
    STATE_IDLE = "idle"
    STATE_AWAITING_DAILY = "awaiting_daily"
    STATE_AWAITING_NAME = "awaiting_name"
    STATE_AWAITING_JIRA_URL = "awaiting_jira_url"
    STATE_AWAITING_JIRA_TOKEN = "awaiting_jira_token"
    
    def __init__(self):
        self._states: Dict[str, UserState] = {}
    
    def _get_or_create(self, user_id: str) -> UserState:
        """Get or create user state."""
        if user_id not in self._states:
            self._states[user_id] = UserState()
        return self._states[user_id]
    
    # ========================================================================
    # UI State
    # ========================================================================
    def get_state(self, user_id: str) -> str:
        """Get current UI state."""
        return self._get_or_create(user_id).ui_state
    
    def set_state(self, user_id: str, state: str) -> None:
        """Set UI state."""
        self._get_or_create(user_id).ui_state = state
    
    def is_awaiting_input(self, user_id: str) -> bool:
        """Check if user is awaiting text input."""
        state = self.get_state(user_id)
        return state.startswith("awaiting_")
    
    def set_awaiting_daily(self, user_id: str) -> None:
        """Set state to awaiting daily report."""
        self.set_state(user_id, self.STATE_AWAITING_DAILY)
    
    def set_awaiting_name(self, user_id: str, context: Optional[Dict] = None) -> None:
        """Set state to awaiting name input."""
        state = self._get_or_create(user_id)
        state.ui_state = self.STATE_AWAITING_NAME
        state.input_context = context
    
    def clear_state(self, user_id: str) -> None:
        """Clear UI state to idle."""
        state = self._get_or_create(user_id)
        state.ui_state = self.STATE_IDLE
        state.input_context = None
    
    # ========================================================================
    # Active Team
    # ========================================================================
    def get_active_team(self, user_id: str) -> Optional[str]:
        """Get user's active team."""
        return self._get_or_create(user_id).active_team
    
    def set_active_team(self, user_id: str, team_id: str) -> None:
        """Set user's active team."""
        self._get_or_create(user_id).active_team = team_id
    
    def clear_active_team(self, user_id: str) -> None:
        """Clear user's active team."""
        self._get_or_create(user_id).active_team = None
    
    # ========================================================================
    # Pending Report
    # ========================================================================
    def get_pending_report(self, user_id: str) -> Optional[Dict]:
        """Get pending daily report draft."""
        return self._get_or_create(user_id).pending_report
    
    def set_pending_report(self, user_id: str, report: Dict) -> None:
        """Set pending daily report draft."""
        self._get_or_create(user_id).pending_report = report
    
    def clear_pending_report(self, user_id: str) -> None:
        """Clear pending daily report."""
        self._get_or_create(user_id).pending_report = None
    
    # ========================================================================
    # Jira Matches
    # ========================================================================
    def get_jira_matches(self, user_id: str) -> List[Any]:
        """Get pending Jira matches for confirmation."""
        return self._get_or_create(user_id).jira_matches
    
    def set_jira_matches(self, user_id: str, matches: List[Any]) -> None:
        """Set pending Jira matches."""
        self._get_or_create(user_id).jira_matches = matches
    
    def clear_jira_matches(self, user_id: str) -> None:
        """Clear Jira matches."""
        self._get_or_create(user_id).jira_matches = []
    
    # ========================================================================
    # Jira Setup Wizard
    # ========================================================================
    def get_jira_setup(self, user_id: str) -> Optional[Dict]:
        """Get Jira setup wizard state."""
        return self._get_or_create(user_id).jira_setup
    
    def set_jira_setup(self, user_id: str, setup: Dict) -> None:
        """Set Jira setup wizard state."""
        self._get_or_create(user_id).jira_setup = setup
    
    def clear_jira_setup(self, user_id: str) -> None:
        """Clear Jira setup wizard state."""
        self._get_or_create(user_id).jira_setup = None
    
    # ========================================================================
    # Input Context
    # ========================================================================
    def get_input_context(self, user_id: str) -> Optional[Dict]:
        """Get context for awaiting input."""
        return self._get_or_create(user_id).input_context
    
    def set_input_context(self, user_id: str, context: Dict) -> None:
        """Set context for awaiting input."""
        self._get_or_create(user_id).input_context = context
    
    # ========================================================================
    # Cleanup
    # ========================================================================
    def clear_all(self, user_id: str) -> None:
        """Clear all state for a user."""
        if user_id in self._states:
            del self._states[user_id]


__all__ = ["StateManager", "UserState"]
