"""Team Handlers - Team management, members, invites."""
from __future__ import annotations

from typing import Dict, Optional

from src.integrations.telegram.handlers.base import BaseHandler
from src.integrations.telegram.constants import UIState
from src.integrations.telegram.screens import (
    screen_error,
    screen_invite,
    screen_member_details,
    screen_message,
    screen_request_sent,
    screen_team_members,
    screen_team_menu,
    screen_team_stats,
    screen_display_name_prompt,
    screen_leave_team_confirm,
    screen_role_select,
    screen_team_rename_prompt,
    screen_poll_settings,
    screen_poll_who,
    screen_poll_schedule,
)
from src.domain.entities.team import WEEKDAYS, ALL_DAYS


class TeamHandlers(BaseHandler):
    """Handlers for team management operations."""
    
    # ========================================================================
    # Team Menu
    # ========================================================================
    def build_team_menu(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build team menu screen."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Доступно только тимлидам.", message_id)
        self._set_state(user_id, UIState.MENU_TEAM)
        jira_connected = self._is_jira_connected(team_id)
        return self._with_message_id(
            screen_team_menu(chat_id, is_teamlead=True, jira_connected=jira_connected),
            message_id
        )

    # ========================================================================
    # Team Members
    # ========================================================================
    def build_team_members(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build team members list screen."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        cfg = self.schedule_service.get_team_config(team_id)
        jira_connected = self._is_jira_connected(team_id)
        
        return self._with_message_id(
            screen_team_members(chat_id, cfg.members, jira_connected=jira_connected),
            message_id
        )

    def build_member_details(self, chat_id: int, user_id: str, member_id: str, message_id: Optional[int] = None) -> Dict:
        """Build member details screen."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        cfg = self.schedule_service.get_team_config(team_id)
        member = next((m for m in cfg.members if m.user_id == member_id), None)
        
        if not member:
            return self._error_response(chat_id, "Участник не найден.", message_id)
        
        jira_connected = self._is_jira_connected(team_id)
        
        return self._with_message_id(
            screen_member_details(chat_id, member, jira_connected=jira_connected),
            message_id
        )

    def build_team_stats(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build team statistics screen."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        cfg = self.schedule_service.get_team_config(team_id)
        jira_connected = self._is_jira_connected(team_id)
        return self._with_message_id(
            screen_team_stats(
                chat_id=chat_id,
                team_name=cfg.name or cfg.team_id,
                timezone_str=cfg.timezone,
                daily_time=cfg.daily_time,
                members=cfg.members,
                is_teamlead=True,
                jira_connected=jira_connected,
            ),
            message_id
        )

    # ========================================================================
    # Request Reports
    # ========================================================================
    def build_request_reports(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Request daily reports from team members."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        cfg = self.schedule_service.get_team_config(team_id)
        
        # Get all members who should report (allow repeated requests)
        to_remind = [m for m in cfg.members if m.should_report]
        
        # Build broadcast messages
        broadcast = []
        for member in to_remind:
            # Don't send reminder to the teamlead who requested it
            if member.user_id == user_id:
                continue
            broadcast.append({
                "chat_id": member.user_id,
                "text": f"📝 Напоминание: пора заполнить daily-отчёт для команды {cfg.name or team_id}!",
            })
        
        result = self._with_message_id(
            screen_request_sent(chat_id, sent_count=len(broadcast), skipped_count=0),
            message_id
        )
        result["broadcast"] = broadcast
        return result

    # ========================================================================
    # Invite Management
    # ========================================================================
    def build_invite_screen(
        self,
        chat_id: int,
        user_id: str,
        role: str = "dev",
        force_new: bool = False,
        revoke_token: Optional[str] = None,
        message_id: Optional[int] = None,
    ) -> Dict:
        """Build invite link screen."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        # Revoke if requested
        if revoke_token:
            self.invite_service.revoke(revoke_token)
        
        # Get or create invite
        if force_new:
            invite = self.invite_service.create_invite(team_id, user_id, default_role=role)
        else:
            # Try to get existing active invite, create new if none exists
            invite = self.invite_service.get_active_for_team(team_id, role=role)
            if not invite:
                invite = self.invite_service.create_invite(team_id, user_id, default_role=role)
        
        if not invite:
            return self._error_response(chat_id, "Не удалось создать ссылку.", message_id)
        
        # Cache current view
        self._invite_view[user_id] = {"role": role, "token": invite.token}
        
        # Get team config for display
        cfg = self.schedule_service.get_team_config(team_id)
        
        return self._with_message_id(
            screen_invite(
                chat_id=chat_id,
                bot_username=self.bot_username,
                team_id=team_id,
                team_name=cfg.name or team_id,
                invite_token=invite.token,
                invite_role=role,
            ),
            message_id
        )

    def handle_invite_join(self, chat_id: int, user_id: str, team_id: str, token: str) -> Dict:
        """Handle invite link join - triggers onboarding or team switch confirmation."""
        from src.integrations.telegram.screens import get_reply_keyboard, screen_onboard_name, screen_switch_team_confirm
        
        # First validate the invite without using it
        invite = self.invite_service.get_by_token(token, team_id)
        if not invite:
            return {
                "chat_id": chat_id,
                "text": "❌ Ссылка недействительна или истекла.",
                "reply_markup": get_reply_keyboard(),
            }
        
        # Check if user already has teams
        user_teams = self.schedule_service.list_user_teams(user_id)
        if user_teams:
            # User already has a team - check if it's not the same team
            if team_id not in user_teams:
                # Get current team name for display
                current_team_cfg = self.schedule_service.get_team_config(user_teams[0])
                current_team_name = current_team_cfg.name or user_teams[0]
                # Get new team name
                new_team_cfg = self.schedule_service.get_team_config(team_id)
                new_team_name = new_team_cfg.name or team_id
                # Show switch confirmation
                return screen_switch_team_confirm(
                    chat_id=chat_id,
                    current_team_name=current_team_name,
                    new_team_name=new_team_name,
                    new_team_id=team_id,
                    token=token,
                )
            else:
                # User is already in this team
                return {
                    "chat_id": chat_id,
                    "text": "✅ Вы уже состоите в этой команде.",
                    "reply_markup": get_reply_keyboard(),
                }
        
        # Now validate and use the invite
        invite = self.invite_service.validate_and_use(token, team_id)
        if not invite:
            return {
                "chat_id": chat_id,
                "text": "❌ Ссылка недействительна или истекла.",
                "reply_markup": get_reply_keyboard(),
            }
        
        self.schedule_service.ensure_member(
            team_id, user_id, role=invite.default_role, status="active", should_report=True
        )
        self._set_active_team(user_id, team_id)
        
        # Start onboarding flow instead of just showing success
        tg_data = self._tg_profile.get(user_id, {})
        tg_name = tg_data.get("first_name", "")
        if tg_data.get("last_name"):
            tg_name += " " + tg_data["last_name"]
        tg_name = tg_name.strip() or None
        tg_username = tg_data.get("username")
        
        return screen_onboard_name(chat_id, tg_name, tg_username)

    # ========================================================================
    # Member Name Management
    # ========================================================================
    def build_member_name_prompt(self, chat_id: int, user_id: str, member_id: str, message_id: Optional[int] = None) -> Dict:
        """Show prompt to set member's display name."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        cfg = self.schedule_service.get_team_config(team_id)
        member = next((m for m in cfg.members if m.user_id == member_id), None)
        
        if not member:
            return self._error_response(chat_id, "Участник не найден.", message_id)
        
        self._set_state(user_id, f"await_member_name:{member_id}")
        current_name = member.get_display_name() if hasattr(member, 'get_display_name') else member_id
        
        return self._with_message_id(
            screen_display_name_prompt(chat_id, current_name),
            message_id
        )

    def handle_member_name_input(self, chat_id: int, user_id: str, member_id: str, text: str) -> Dict:
        """Handle member name input from teamlead."""
        self._clear_state(user_id)
        team_id = self._get_active_lead_team(user_id)
        
        if not team_id:
            return self._error_response(chat_id, "Нет прав.")
        
        new_name = text.strip()[:50]
        if not new_name:
            return self._error_response(chat_id, "Имя не может быть пустым.")
        
        success = self.schedule_service.set_display_name(team_id, member_id, new_name)
        
        if success:
            return self.build_member_details(chat_id, user_id, member_id)
        else:
            return self._error_response(chat_id, "Не удалось изменить имя.")

    # ========================================================================
    # Leave Team
    # ========================================================================
    def build_leave_team_confirm(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Show leave team confirmation screen."""
        team_id = self._get_active_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Вы не в команде.", message_id)
        
        cfg = self.schedule_service.get_team_config(team_id)
        team_name = cfg.name or team_id if cfg else team_id
        
        return self._with_message_id(screen_leave_team_confirm(chat_id, team_name), message_id)

    def handle_leave_team(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Handle user leaving team."""
        team_id = self._get_active_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Вы не в команде.", message_id)
        
        success = self.schedule_service.leave_team(team_id, user_id)
        
        if success:
            self._active_team.pop(user_id, None)
            # Show no-team screen after leaving
            from src.integrations.telegram.screens import screen_main_menu_no_team
            return self._with_message_id(screen_main_menu_no_team(chat_id), message_id)
        else:
            return self._error_response(chat_id, "Не удалось выйти из команды.", message_id)

    def handle_switch_team_confirm(self, chat_id: int, user_id: str, new_team_id: str, token: str) -> Dict:
        """Handle confirmed team switch - leave current team and join new one."""
        from src.integrations.telegram.screens import get_reply_keyboard, screen_onboard_name
        
        # Leave all current teams
        user_teams = self.schedule_service.list_user_teams(user_id)
        for team_id in user_teams:
            self.schedule_service.leave_team(team_id, user_id)
        self._active_team.pop(user_id, None)
        
        # Now join the new team via invite
        invite = self.invite_service.validate_and_use(token, new_team_id)
        if not invite:
            return {
                "chat_id": chat_id,
                "text": "❌ Ссылка недействительна или истекла.",
                "reply_markup": get_reply_keyboard(),
            }
        
        self.schedule_service.ensure_member(
            new_team_id, user_id, role=invite.default_role, status="active", should_report=True
        )
        self._set_active_team(user_id, new_team_id)
        
        # Start onboarding flow
        tg_data = self._tg_profile.get(user_id, {})
        tg_name = tg_data.get("first_name", "")
        if tg_data.get("last_name"):
            tg_name += " " + tg_data["last_name"]
        tg_name = tg_name.strip() or None
        tg_username = tg_data.get("username")
        
        return screen_onboard_name(chat_id, tg_name, tg_username)

    def handle_switch_team_cancel(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Handle cancelled team switch - return to main menu."""
        return self._build_main_menu(chat_id, user_id, message_id)

    # ========================================================================
    # Role Management
    # ========================================================================
    def build_role_select(self, chat_id: int, user_id: str, member_id: str, message_id: Optional[int] = None) -> Dict:
        """Show role selection screen for member."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        cfg = self.schedule_service.get_team_config(team_id)
        member = next((m for m in cfg.members if m.user_id == member_id), None)
        
        if not member:
            return self._error_response(chat_id, "Участник не найден.", message_id)
        
        return self._with_message_id(
            screen_role_select(chat_id, member_id, member.role),
            message_id
        )

    def handle_role_change(self, chat_id: int, user_id: str, member_id: str, role_code: str, message_id: Optional[int] = None) -> Dict:
        """Handle role change for team member."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        # Validate role
        valid_roles = ("dev", "qa", "pm")
        if role_code not in valid_roles:
            return self._error_response(chat_id, "Неверная роль.", message_id)
        
        # Update role
        success = self.schedule_service.set_member_role(team_id, member_id, role_code)
        
        if success:
            return self.build_member_details(chat_id, user_id, member_id, message_id)
        else:
            return self._error_response(chat_id, "Не удалось изменить роль.", message_id)

    # ========================================================================
    # Team Rename
    # ========================================================================
    def build_team_rename_prompt(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Show team rename prompt."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        cfg = self.schedule_service.get_team_config(team_id)
        current_name = cfg.name or team_id if cfg else team_id
        
        self._set_state(user_id, UIState.TEAM_RENAME_INPUT)
        return self._with_message_id(screen_team_rename_prompt(chat_id, current_name), message_id)

    def handle_team_rename_input(self, chat_id: int, user_id: str, text: str) -> Dict:
        """Handle team rename text input."""
        self._clear_state(user_id)
        team_id = self._get_active_lead_team(user_id)
        
        if not team_id:
            return self._error_response(chat_id, "Нет прав.")
        
        new_name = text.strip()[:50]
        if not new_name:
            return self._error_response(chat_id, "Название не может быть пустым.")
        
        success = self.schedule_service.rename_team(team_id, new_name)
        
        if success:
            return screen_message(chat_id, f"✅ Команда переименована в «{new_name}»")
        else:
            return self._error_response(chat_id, "Не удалось переименовать команду.")

    # ========================================================================
    # Poll Settings
    # ========================================================================
    def build_poll_settings(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build poll settings overview screen."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Доступно только тимлидам.", message_id)
        
        cfg = self.schedule_service.get_team_config(team_id)
        if not cfg:
            return self._error_response(chat_id, "Команда не найдена.", message_id)
        
        member_count = len(cfg.members)
        reporting_count = sum(1 for m in cfg.members if m.should_report)
        poll_days = getattr(cfg, 'poll_days', WEEKDAYS)
        poll_enabled = getattr(cfg, 'poll_enabled', True)
        
        return self._with_message_id(
            screen_poll_settings(
                chat_id,
                poll_enabled=poll_enabled,
                poll_days=poll_days,
                daily_time=cfg.daily_time,
                timezone_str=cfg.timezone,
                member_count=member_count,
                reporting_count=reporting_count,
            ),
            message_id
        )

    def build_poll_who(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build 'who to poll' screen."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Доступно только тимлидам.", message_id)
        
        cfg = self.schedule_service.get_team_config(team_id)
        if not cfg:
            return self._error_response(chat_id, "Команда не найдена.", message_id)
        
        members = [
            (m.user_id, m.get_display_name() if hasattr(m, 'get_display_name') else str(m.user_id), m.should_report)
            for m in cfg.members
        ]
        
        return self._with_message_id(screen_poll_who(chat_id, members), message_id)

    def handle_toggle_member_poll(self, chat_id: int, user_id: str, target_user_id: str, message_id: Optional[int] = None) -> Dict:
        """Toggle member's participation in polls."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        # Toggle participation
        success = self.schedule_service.toggle_member_participation(team_id, target_user_id)
        if not success:
            return self._error_response(chat_id, "Не удалось изменить настройку.", message_id)
        
        # Refresh screen
        return self.build_poll_who(chat_id, user_id, message_id)

    def build_poll_schedule(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build schedule settings screen."""
        from src.integrations.telegram.constants import UIState
        
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Доступно только тимлидам.", message_id)
        
        cfg = self.schedule_service.get_team_config(team_id)
        if not cfg:
            return self._error_response(chat_id, "Команда не найдена.", message_id)
        
        poll_days = getattr(cfg, 'poll_days', WEEKDAYS)
        
        # Set context so time/tz pickers know to return here
        self._set_state(user_id, UIState.PICKER_FROM_SCHEDULE)
        
        return self._with_message_id(
            screen_poll_schedule(chat_id, poll_days, cfg.daily_time, cfg.timezone),
            message_id
        )

    def handle_toggle_poll_day(self, chat_id: int, user_id: str, day: int, message_id: Optional[int] = None) -> Dict:
        """Toggle a specific day in poll schedule."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        cfg = self.schedule_service.get_team_config(team_id)
        if not cfg:
            return self._error_response(chat_id, "Команда не найдена.", message_id)
        
        current_days = getattr(cfg, 'poll_days', WEEKDAYS)
        day_bit = 1 << day
        new_days = current_days ^ day_bit  # Toggle the bit
        
        self.schedule_service.set_poll_days(team_id, new_days)
        return self.build_poll_schedule(chat_id, user_id, message_id)

    def handle_set_poll_days_preset(self, chat_id: int, user_id: str, preset: str, message_id: Optional[int] = None) -> Dict:
        """Set poll days to a preset (weekdays, all, clear)."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        if preset == "weekdays":
            new_days = WEEKDAYS
        elif preset == "all":
            new_days = ALL_DAYS
        else:  # clear
            new_days = 0
        
        self.schedule_service.set_poll_days(team_id, new_days)
        return self.build_poll_schedule(chat_id, user_id, message_id)

    def handle_set_poll_enabled(self, chat_id: int, user_id: str, enabled: bool, message_id: Optional[int] = None) -> Dict:
        """Enable or disable polls for the team."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        self.schedule_service.set_poll_enabled(team_id, enabled)
        return self.build_poll_settings(chat_id, user_id, message_id)


__all__ = ["TeamHandlers"]
