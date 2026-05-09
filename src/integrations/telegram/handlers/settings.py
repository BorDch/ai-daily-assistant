"""Settings Handlers - User and team settings management."""
from __future__ import annotations

from typing import Dict, Optional

from src.integrations.telegram.handlers.base import BaseHandler
from src.integrations.telegram.constants import UIState, TIMEZONE_CODE_TO_NAME
from src.integrations.telegram.screens import (
    screen_error,
    screen_message,
    screen_settings,
    screen_status,
    screen_time_picker,
    screen_timezone_picker,
    screen_display_name_prompt,
    screen_display_name_onboarding,
)


class SettingsHandlers(BaseHandler):
    """Handlers for settings operations."""
    
    # ========================================================================
    # Settings Menu
    # ========================================================================
    def build_settings(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build settings screen."""
        self._set_state(user_id, UIState.MENU_SETTINGS)
        team_id = self._get_active_team(user_id)
        
        if not team_id:
            return self._error_response(chat_id, "Настройки недоступны: нет команды.", message_id)
        
        cfg = self.schedule_service.get_team_config(team_id)
        member = next((m for m in cfg.members if m.user_id == user_id), None)
        participates = member.should_report if member else False
        is_teamlead = self._is_teamlead(user_id)
        
        # Get display name
        display_name = member.get_display_name() if member and hasattr(member, 'get_display_name') else None
        
        # Check Jira availability
        jira_available = False
        jira_linked = False
        jira_email = None
        if self.jira_service:
            jira_cfg = self.jira_service.get_team_config(team_id)
            jira_available = jira_cfg is not None
            if jira_available and member:
                jira_linked = bool(member.jira_account_id)
                jira_email = getattr(member, 'jira_email', None) or member.jira_display_name
        
        return self._with_message_id(
            screen_settings(
                chat_id=chat_id,
                daily_time=cfg.daily_time,
                timezone_str=cfg.timezone,
                participates=participates,
                jira_available=jira_available,
                jira_linked=jira_linked,
                jira_email=jira_email,
                is_teamlead=is_teamlead,
                display_name=display_name,
            ),
            message_id
        )

    def build_status(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build user status screen."""
        team_id = self._get_active_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Вы не в команде.", message_id)
        
        cfg = self.schedule_service.get_team_config(team_id)
        member = next((m for m in cfg.members if m.user_id == user_id), None)
        
        if not member:
            return self._error_response(chat_id, "Запись участника не найдена.", message_id)
        
        display_name = member.get_display_name() if hasattr(member, 'get_display_name') else None
        
        return self._with_message_id(
            screen_status(
                chat_id=chat_id,
                user_id=user_id,
                team_name=cfg.name or cfg.team_id,
                role=member.role,
                status=member.status,
                participates=member.should_report,
                daily_time=cfg.daily_time,
                timezone_str=cfg.timezone,
                last_report_at=str(member.last_report_at) if member.last_report_at else None,
                is_teamlead=self._is_teamlead(user_id),
                display_name=display_name,
            ),
            message_id
        )

    # ========================================================================
    # Time/Timezone Settings
    # ========================================================================
    def handle_set_time(self, chat_id: int, user_id: str, time_str: str, message_id: Optional[int] = None) -> Dict:
        """Set daily poll time. Returns to correct screen based on context."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        self.schedule_service.set_daily_time(team_id, time_str)
        
        # Return to correct screen based on context
        context = self._get_state(user_id)
        if context == UIState.PICKER_FROM_SCHEDULE:
            self._clear_state(user_id)
            # Import here to avoid circular import
            from src.integrations.telegram.handlers.team import TeamHandlers
            team_handler = TeamHandlers(
                self.pipeline, self.schedule_service, self.invite_service,
                self.bot_username, self.jira_service
            )
            team_handler._pending = self._pending
            team_handler._ui_state = self._ui_state
            team_handler._active_team = self._active_team
            return team_handler.build_poll_schedule(chat_id, user_id, message_id)
        
        return self.build_settings(chat_id, user_id, message_id)

    def handle_set_timezone(self, chat_id: int, user_id: str, tz_name: str, message_id: Optional[int] = None) -> Dict:
        """Set team timezone. Returns to correct screen based on context."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        self.schedule_service.set_timezone(team_id, tz_name)
        
        # Return to correct screen based on context
        context = self._get_state(user_id)
        if context == UIState.PICKER_FROM_SCHEDULE:
            self._clear_state(user_id)
            from src.integrations.telegram.handlers.team import TeamHandlers
            team_handler = TeamHandlers(
                self.pipeline, self.schedule_service, self.invite_service,
                self.bot_username, self.jira_service
            )
            team_handler._pending = self._pending
            team_handler._ui_state = self._ui_state
            team_handler._active_team = self._active_team
            return team_handler.build_poll_schedule(chat_id, user_id, message_id)
        
        return self.build_settings(chat_id, user_id, message_id)

    # ========================================================================
    # Participation Toggle
    # ========================================================================
    def handle_toggle_participation(self, chat_id: int, user_id: str, force: bool, message_id: Optional[int] = None) -> Dict:
        """Toggle daily participation."""
        team_id = self._get_active_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет команды.", message_id)
        
        self.schedule_service.set_participation(team_id, user_id, should_report=force)
        return self.build_settings(chat_id, user_id, message_id)

    # ========================================================================
    # Display Name
    # ========================================================================
    def build_display_name_prompt(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Show prompt to set own display name."""
        team_id = self._get_active_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет команды.", message_id)
        
        cfg = self.schedule_service.get_team_config(team_id)
        member = next((m for m in cfg.members if m.user_id == user_id), None)
        
        current_name = member.get_display_name() if member and hasattr(member, 'get_display_name') else user_id
        
        self._set_state(user_id, "await_display_name")
        return self._with_message_id(screen_display_name_prompt(chat_id, current_name), message_id)

    def handle_display_name_input(self, chat_id: int, user_id: str, text: str) -> Dict:
        """Handle display name input."""
        self._clear_state(user_id)
        team_id = self._get_active_team(user_id)
        
        if not team_id:
            return self._error_response(chat_id, "Нет команды.")
        
        new_name = text.strip()[:50]
        if not new_name:
            return self._error_response(chat_id, "Имя не может быть пустым.")
        
        success = self.schedule_service.set_display_name(team_id, user_id, new_name)
        
        if success:
            return screen_message(chat_id, f"✅ Имя изменено на: {new_name}")
        else:
            return self._error_response(chat_id, "Не удалось изменить имя.")

    # ========================================================================
    # Display Name Onboarding
    # ========================================================================
    def build_display_name_onboarding(
        self, chat_id: int, user_id: str,
        tg_first_name: Optional[str] = None,
        tg_last_name: Optional[str] = None,
        tg_username: Optional[str] = None,
        message_id: Optional[int] = None,
    ) -> Dict:
        """Show display name onboarding screen for new members."""
        # Build full Telegram name
        tg_name = None
        if tg_first_name:
            tg_name = tg_first_name
            if tg_last_name:
                tg_name += " " + tg_last_name
        
        return self._with_message_id(
            screen_display_name_onboarding(chat_id, tg_name, tg_username),
            message_id
        )

    def handle_display_name_use_tg(
        self, chat_id: int, user_id: str,
        tg_first_name: Optional[str] = None,
        tg_last_name: Optional[str] = None,
        message_id: Optional[int] = None,
    ) -> Dict:
        """Set display name to Telegram name."""
        team_id = self._get_active_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет команды.", message_id)
        
        name = tg_first_name or ""
        if tg_last_name:
            name += " " + tg_last_name
        name = name.strip()[:50]
        
        if not name:
            return self._error_response(chat_id, "Имя Telegram не доступно.", message_id)
        
        self.schedule_service.set_display_name(team_id, user_id, name)
        return screen_message(chat_id, f"✅ Имя установлено: {name}")

    def handle_display_name_use_username(
        self, chat_id: int, user_id: str,
        tg_username: Optional[str] = None,
        message_id: Optional[int] = None,
    ) -> Dict:
        """Set display name to @username."""
        team_id = self._get_active_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет команды.", message_id)
        
        if not tg_username:
            return self._error_response(chat_id, "Username не доступен.", message_id)
        
        name = f"@{tg_username}"
        self.schedule_service.set_display_name(team_id, user_id, name)
        return screen_message(chat_id, f"✅ Имя установлено: {name}")

    def handle_display_name_enter(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Show prompt to enter display name manually."""
        self._set_state(user_id, UIState.DISPLAY_NAME_ENTER)
        return self._with_message_id(
            screen_display_name_prompt(chat_id, current_name=None),
            message_id
        )

    def handle_display_name_skip(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Skip display name setup, return to main menu."""
        return screen_message(chat_id, "✅ Вы можете установить имя позже в настройках.")


__all__ = ["SettingsHandlers"]
