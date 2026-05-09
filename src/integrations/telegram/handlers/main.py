"""Main Telegram Handlers - Composes all handler modules.

This is the main entry point that routes messages and actions to appropriate handlers.
Replaces the monolithic 1700+ line handlers.py with a clean composition.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from src.application.daily.pipeline import DailyReportPipeline
from src.integrations.telegram.constants import (
    Action,
    ReplyButton,
    TIMEZONE_CODE_TO_NAME,
    UIState,
)
from src.integrations.telegram.screens import (
    get_reply_keyboard,
    screen_help,
    screen_help_rules,
    screen_help_role_teamlead,
    screen_help_role_dev,
    screen_help_role_qa,
    screen_main_menu,
    screen_main_menu_no_team,
    screen_start,
    screen_time_picker,
    screen_timezone_picker,
    screen_join_invite_info,
    screen_how_it_works,
    screen_create_team_success,
    screen_onboard_name,
    screen_onboard_participate,
    screen_onboard_complete,
    screen_display_name_prompt,
)
from src.integrations.telegram.handlers.base import BaseHandler
from src.integrations.telegram.handlers.daily import DailyHandlers
from src.integrations.telegram.handlers.team import TeamHandlers
from src.integrations.telegram.handlers.settings import SettingsHandlers
from src.integrations.telegram.handlers.jira import JiraHandlers
from src.integrations.telegram.handlers.analytics import AnalyticsHandlers
from src.services.invite_service import InviteService
from src.services.jira_integration_service import JiraIntegrationService
from src.services.jira_task_matcher import MatchResult
from src.services.schedule_service import ScheduleService


class TelegramHandlers(BaseHandler):
    """Main handler class that composes all domain-specific handlers.
    
    Structure:
    - DailyHandlers: Daily report submission flow
    - TeamHandlers: Team management, members, invites
    - SettingsHandlers: User and team settings
    - JiraHandlers: Jira integration
    - AnalyticsHandlers: Digests, sprint info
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
        super().__init__(pipeline, schedule_service, invite_service, bot_username, jira_service, send_func)
        
        # Initialize domain handlers with shared state
        self._init_handlers()
    
    def _init_handlers(self):
        """Initialize domain-specific handlers with shared state."""
        # Create handlers - they share state via inheritance from BaseHandler
        # We need to share the state dictionaries
        self.daily = DailyHandlers(
            self.pipeline, self.schedule_service, self.invite_service,
            self.bot_username, self.jira_service, self.send_func
        )
        self.team = TeamHandlers(
            self.pipeline, self.schedule_service, self.invite_service,
            self.bot_username, self.jira_service, self.send_func
        )
        self.settings = SettingsHandlers(
            self.pipeline, self.schedule_service, self.invite_service,
            self.bot_username, self.jira_service, self.send_func
        )
        self.jira = JiraHandlers(
            self.pipeline, self.schedule_service, self.invite_service,
            self.bot_username, self.jira_service, self.send_func
        )
        self.analytics = AnalyticsHandlers(
            self.pipeline, self.schedule_service, self.invite_service,
            self.bot_username, self.jira_service, self.send_func
        )
        
        # Share state across all handlers
        self._share_state()
    
    def _share_state(self):
        """Share FSM state dictionaries across all handlers."""
        handlers = [self.daily, self.team, self.settings, self.jira, self.analytics]
        for h in handlers:
            h._pending = self._pending
            h._ui_state = self._ui_state
            h._active_team = self._active_team
            h._invite_view = self._invite_view
            h._jira_setup = self._jira_setup
            h._jira_matches = self._jira_matches
            h._guided_daily = self._guided_daily
            h._tg_profile = self._tg_profile

    def sync_telegram_profile(
        self, user_id: str,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        username: Optional[str] = None,
    ) -> None:
        """Auto-sync Telegram profile data on every update."""
        # Cache in memory
        self._tg_profile[user_id] = {
            "first_name": first_name,
            "last_name": last_name,
            "username": username,
        }
        # Sync to DB for all teams user is in
        teams = self.schedule_service.list_user_teams(user_id)
        for team_id in teams:
            self.schedule_service.sync_telegram_profile(
                team_id, user_id,
                tg_username=username,
                tg_first_name=first_name,
                tg_last_name=last_name,
            )

    # ========================================================================
    # Main Message Router
    # ========================================================================
    def handle_message(self, chat_id: int, user_id: str, text: str) -> Dict:
        """Route incoming text messages."""
        # Bottom menu buttons
        if text in (ReplyButton.MENU, "Меню"):
            return self.handle_main_menu(chat_id, user_id)
        if text in (ReplyButton.DAILY, "Daily"):
            return self.daily.handle_prompt_daily(chat_id, user_id)
        if text in (ReplyButton.HELP, "/help"):
            return self.handle_help(chat_id, user_id)

        # Legacy confirm/edit text commands
        if text in ("/confirm", "Подтвердить отправку"):
            return self.daily.handle_confirm(chat_id, user_id)
        if text in ("/edit", "Отредактировать"):
            return self.daily.handle_edit(chat_id, user_id)

        # Start and invite handling
        if text.startswith("/start"):
            if text.startswith("/start invite_"):
                parts = text.split(maxsplit=1)
                payload = parts[1].replace("invite_", "") if len(parts) > 1 else ""
                # Format: team_749038241_44962e_vVgRX8pSGwo0uZ2ZX7
                # team_id contains underscores, token is after last underscore
                last_underscore = payload.rfind("_")
                if last_underscore > 0:
                    team_id = payload[:last_underscore]
                    token = payload[last_underscore + 1:]
                    return self.team.handle_invite_join(chat_id, user_id, team_id, token)
            return self.handle_start(chat_id, user_id)

        # Stateful input handling
        state = self._get_state(user_id)
        if state == UIState.AWAIT_DAILY:
            return self.daily.handle_daily_input(chat_id, user_id, text)
        
        # Tab-based daily input states
        if state in (UIState.DAILY_TAB_YESTERDAY, UIState.DAILY_TAB_TODAY, UIState.DAILY_TAB_BLOCKERS):
            return self.daily.handle_tab_input(chat_id, user_id, text)
        
        # Guided daily blocker text input
        if state == UIState.DAILY_BLOCKER_TEXT:
            return self.daily.handle_guided_blocker_text(chat_id, user_id, text)
        
        # Display name input states
        if state == "await_display_name":
            return self.settings.handle_display_name_input(chat_id, user_id, text)
        if state == UIState.DISPLAY_NAME_ENTER:
            return self.settings.handle_display_name_input(chat_id, user_id, text)
        if state == UIState.ONBOARD_NAME_INPUT:
            return self._handle_onboard_name_text(chat_id, user_id, text)
        if state and state.startswith("await_member_name:"):
            member_id = state.replace("await_member_name:", "")
            return self.team.handle_member_name_input(chat_id, user_id, member_id, text)
        if state == UIState.TEAM_RENAME_INPUT:
            return self.team.handle_team_rename_input(chat_id, user_id, text)
        
        # Jira setup wizard states
        if state and state.startswith("jira_setup_"):
            return self.jira.handle_jira_setup_input(chat_id, user_id, text, state)
        if state == "await_jira_email":
            return self.jira.handle_jira_email_input(chat_id, user_id, text)
        if state == "await_jira_email_for_member":
            return self.jira.handle_jira_email_for_member(chat_id, user_id, text)

        # Default: show main menu
        return self.handle_main_menu(chat_id, user_id)

    # ========================================================================
    # Callback Action Router
    # ========================================================================
    def handle_action(self, chat_id: int, user_id: str, action: str, message_id: Optional[int] = None) -> Dict:
        """Route callback query actions."""
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"handle_action: action={action}, user_id={user_id}, message_id={message_id}")
        
        # Navigation
        if action in (Action.BACK, Action.ROOT):
            return self._build_main_menu(chat_id, user_id, message_id)
        
        # No-team actions (new user)
        if action == Action.CREATE_TEAM:
            return self._handle_create_team(chat_id, user_id, message_id)
        if action == Action.JOIN_INVITE_INFO:
            return self._with_message_id(screen_join_invite_info(chat_id), message_id)
        if action == Action.HOW_IT_WORKS:
            return self._with_message_id(screen_how_it_works(chat_id), message_id)
        
        # Onboarding actions (after invite join)
        if action == Action.ONBOARD_NAME_TG:
            return self._handle_onboard_name_tg(chat_id, user_id, message_id)
        if action == Action.ONBOARD_NAME_USERNAME:
            return self._handle_onboard_name_username(chat_id, user_id, message_id)
        if action == Action.ONBOARD_NAME_ENTER:
            return self._handle_onboard_name_enter(chat_id, user_id, message_id)
        if action == Action.ONBOARD_NAME_SKIP:
            return self._handle_onboard_name_skip(chat_id, user_id, message_id)
        if action == Action.ONBOARD_PARTICIPATE_YES:
            return self._handle_onboard_participate(chat_id, user_id, True, message_id)
        if action == Action.ONBOARD_PARTICIPATE_NO:
            return self._handle_onboard_participate(chat_id, user_id, False, message_id)
        
        # Main menu actions
        if action == Action.TEAM:
            return self.team.build_team_menu(chat_id, user_id, message_id)
        if action == Action.SETTINGS:
            return self.settings.build_settings(chat_id, user_id, message_id)
        if action == Action.ANALYTICS:
            return self.analytics.build_analytics_menu(chat_id, user_id, message_id)
        
        # Digest/Analytics actions
        if action == Action.DIGEST_TEAM:
            return self.analytics.build_team_digest(chat_id, user_id, message_id)
        if action == Action.DIGEST_PERSONAL:
            return self.analytics.build_personal_digest(chat_id, user_id, message_id)
        if action == Action.DIGEST_RISKS:
            return self.analytics.build_risks(chat_id, user_id, message_id)
        if action == Action.DIGEST_BLOCKERS:
            return self.analytics.build_blockers(chat_id, user_id, message_id)
        if action.startswith(Action.DIGEST_BLOCKERS_PAGE_PREFIX):
            page = int(action[len(Action.DIGEST_BLOCKERS_PAGE_PREFIX):])
            return self.analytics.build_blockers_page(chat_id, user_id, page, message_id)
        if action.startswith(Action.DIGEST_BLOCKER_PREFIX):
            blocker_idx = int(action[len(Action.DIGEST_BLOCKER_PREFIX):])
            return self.analytics.build_blocker_card(chat_id, user_id, blocker_idx, message_id)
        if action == Action.DIGEST_OVERDUE:
            return self.analytics.build_overdue(chat_id, user_id, message_id)
        if action == Action.DIGEST_MEMBERS:
            return self.analytics.build_members_list(chat_id, user_id, message_id)
        if action.startswith(Action.DIGEST_MEMBER_PREFIX):
            target_user_id = action[len(Action.DIGEST_MEMBER_PREFIX):]
            return self.analytics.build_member_card(chat_id, user_id, target_user_id, message_id)
        if action.startswith(Action.DIGEST_REMIND_PREFIX):
            target_user_id = action[len(Action.DIGEST_REMIND_PREFIX):]
            return self.analytics.remind_member(chat_id, user_id, target_user_id, message_id)
        if action == Action.DIGEST_REMIND_ALL:
            return self.analytics.remind_all_overdue(chat_id, user_id, message_id)
        
        # Escalation actions
        if action.startswith(Action.ESCALATE_BLOCKER_PREFIX):
            blocker_idx = int(action[len(Action.ESCALATE_BLOCKER_PREFIX):])
            return self.analytics.build_escalation_menu(chat_id, user_id, blocker_idx, message_id)
        if action == Action.ESCALATE_TO_LEAD:
            return self.analytics.handle_escalate_to_lead(chat_id, user_id, message_id)
        if action == Action.ESCALATE_NOTIFY_ONLY:
            return self.analytics.handle_escalate_notify_only(chat_id, user_id, message_id)
        if action == Action.ESCALATE_CREATE_JIRA:
            return self.analytics.handle_escalate_create_jira(chat_id, user_id, message_id)
        if action == Action.ESCALATE_COMMENT_JIRA:
            return self.analytics.handle_escalate_comment_jira(chat_id, user_id, message_id)
        
        # Daily flow
        if action in (Action.DAILY, "daily"):
            return self.daily.handle_prompt_daily(chat_id, user_id, message_id)
        if action in (Action.STATUS, "status"):
            return self.settings.build_status(chat_id, user_id, message_id)
        if action == Action.HELP:
            return self.handle_help(chat_id, user_id)
        if action == Action.HELP_RULES:
            return screen_help_rules(chat_id)
        if action == Action.HELP_ROLE_TEAMLEAD:
            return screen_help_role_teamlead(chat_id)
        if action == Action.HELP_ROLE_DEV:
            return screen_help_role_dev(chat_id)
        if action == Action.HELP_ROLE_QA:
            return screen_help_role_qa(chat_id)
        if action == Action.CONFIRM:
            return self.daily.handle_confirm(chat_id, user_id)
        if action == Action.EDIT:
            return self.daily.handle_edit(chat_id, user_id)
        if action == Action.SKIP:
            return self.daily.handle_skip_today(chat_id, user_id)

        # Team menu actions
        if action == Action.TEAM_MEMBERS:
            return self.team.build_team_members(chat_id, user_id, message_id)
        if action == Action.TEAM_STATS:
            return self.team.build_team_stats(chat_id, user_id, message_id)
        if action == Action.TEAM_REQUEST:
            return self.team.build_request_reports(chat_id, user_id, message_id)
        if action == Action.TEAM_RENAME:
            return self.team.build_team_rename_prompt(chat_id, user_id, message_id)

        # Poll settings actions
        if action == Action.POLL_SETTINGS:
            return self.team.build_poll_settings(chat_id, user_id, message_id)
        if action == Action.POLL_WHO:
            return self.team.build_poll_who(chat_id, user_id, message_id)
        if action == Action.POLL_SCHEDULE:
            return self.team.build_poll_schedule(chat_id, user_id, message_id)
        if action.startswith(Action.POLL_TOGGLE_MEMBER_PREFIX):
            target_user_id = action[len(Action.POLL_TOGGLE_MEMBER_PREFIX):]
            return self.team.handle_toggle_member_poll(chat_id, user_id, target_user_id, message_id)
        if action.startswith(Action.POLL_DAYS_PREFIX):
            day = int(action[len(Action.POLL_DAYS_PREFIX):])
            return self.team.handle_toggle_poll_day(chat_id, user_id, day, message_id)
        if action == Action.POLL_DAYS_WEEKDAYS:
            return self.team.handle_set_poll_days_preset(chat_id, user_id, "weekdays", message_id)
        if action == Action.POLL_DAYS_ALL:
            return self.team.handle_set_poll_days_preset(chat_id, user_id, "all", message_id)
        if action == Action.POLL_DAYS_CLEAR:
            return self.team.handle_set_poll_days_preset(chat_id, user_id, "clear", message_id)
        if action == Action.POLL_ENABLED_ON:
            return self.team.handle_set_poll_enabled(chat_id, user_id, True, message_id)
        if action == Action.POLL_ENABLED_OFF:
            return self.team.handle_set_poll_enabled(chat_id, user_id, False, message_id)

        # Invite actions
        if action.startswith(Action.INVITE_SHOW_PREFIX):
            role = action[len(Action.INVITE_SHOW_PREFIX):]
            return self.team.build_invite_screen(chat_id, user_id, role=role, message_id=message_id)
        if action.startswith(Action.INVITE_NEW_PREFIX):
            role = action[len(Action.INVITE_NEW_PREFIX):]
            return self.team.build_invite_screen(chat_id, user_id, role=role, force_new=True, message_id=message_id)
        if action.startswith(Action.INVITE_REVOKE_PREFIX):
            token = action[len(Action.INVITE_REVOKE_PREFIX):]
            role = self._invite_view.get(user_id, {}).get("role", "dev")
            return self.team.build_invite_screen(chat_id, user_id, role=role, revoke_token=token, message_id=message_id)

        # Settings actions
        if action == Action.SETTINGS_TIME:
            return self._with_message_id(screen_time_picker(chat_id, page=0), message_id)
        if action == Action.SETTINGS_TZ:
            return self._with_message_id(screen_timezone_picker(chat_id, page=0), message_id)
        if action.startswith(Action.SETTINGS_TIME_PAGE_PREFIX):
            page = int(action[len(Action.SETTINGS_TIME_PAGE_PREFIX):])
            return self._with_message_id(screen_time_picker(chat_id, page=page), message_id)
        if action.startswith(Action.SETTINGS_SET_TIME_PREFIX):
            time_str = action[len(Action.SETTINGS_SET_TIME_PREFIX):]
            return self.settings.handle_set_time(chat_id, user_id, time_str, message_id)
        if action.startswith(Action.SETTINGS_TZ_PAGE_PREFIX):
            page = int(action[len(Action.SETTINGS_TZ_PAGE_PREFIX):])
            return self._with_message_id(screen_timezone_picker(chat_id, page=page), message_id)
        if action.startswith(Action.SETTINGS_SET_TZ_PREFIX):
            tz_code = action[len(Action.SETTINGS_SET_TZ_PREFIX):]
            tz_name = TIMEZONE_CODE_TO_NAME.get(tz_code, tz_code)
            return self.settings.handle_set_timezone(chat_id, user_id, tz_name, message_id)
        if action == Action.SETTINGS_ON:
            return self.settings.handle_toggle_participation(chat_id, user_id, force=True, message_id=message_id)
        if action == Action.SETTINGS_OFF:
            return self.settings.handle_toggle_participation(chat_id, user_id, force=False, message_id=message_id)
        if action == Action.SETTINGS_DISPLAY_NAME:
            return self.settings.build_display_name_prompt(chat_id, user_id, message_id)
        
        # Display name onboarding actions
        if action == Action.DISPLAY_NAME_USE_TG:
            tg_data = self._tg_profile.get(user_id, {})
            return self.settings.handle_display_name_use_tg(
                chat_id, user_id,
                tg_first_name=tg_data.get("first_name"),
                tg_last_name=tg_data.get("last_name"),
                message_id=message_id
            )
        if action == Action.DISPLAY_NAME_USE_USERNAME:
            tg_data = self._tg_profile.get(user_id, {})
            return self.settings.handle_display_name_use_username(
                chat_id, user_id,
                tg_username=tg_data.get("username"),
                message_id=message_id
            )
        if action == Action.DISPLAY_NAME_ENTER:
            return self.settings.handle_display_name_enter(chat_id, user_id, message_id)
        if action == Action.DISPLAY_NAME_SKIP:
            return self.settings.handle_display_name_skip(chat_id, user_id, message_id)
        
        # Leave team actions
        if action == Action.LEAVE_TEAM:
            return self.team.build_leave_team_confirm(chat_id, user_id, message_id)
        if action == Action.LEAVE_TEAM_CONFIRM:
            return self.team.handle_leave_team(chat_id, user_id, message_id)
        
        # Switch team actions (when user with existing team clicks invite)
        if action.startswith(Action.SWITCH_TEAM_CONFIRM_PREFIX):
            # Format: menu:switch_team:team_id_token
            payload = action[len(Action.SWITCH_TEAM_CONFIRM_PREFIX):]
            last_underscore = payload.rfind("_")
            if last_underscore > 0:
                new_team_id = payload[:last_underscore]
                token = payload[last_underscore + 1:]
                return self.team.handle_switch_team_confirm(chat_id, user_id, new_team_id, token)
        if action == Action.SWITCH_TEAM_CANCEL:
            return self.team.handle_switch_team_cancel(chat_id, user_id, message_id)
        
        # Member actions
        if action.startswith(Action.MEMBER_SET_NAME_PREFIX):
            member_id = action[len(Action.MEMBER_SET_NAME_PREFIX):]
            return self.team.build_member_name_prompt(chat_id, user_id, member_id, message_id)
        if action.startswith(Action.MEMBER_SET_ROLE_PREFIX):
            member_id = action[len(Action.MEMBER_SET_ROLE_PREFIX):]
            return self.team.build_role_select(chat_id, user_id, member_id, message_id)
        if action.startswith(Action.MEMBER_ROLE_SELECT_PREFIX):
            parts = action[len(Action.MEMBER_ROLE_SELECT_PREFIX):].split(":")
            if len(parts) == 2:
                member_id, role_code = parts
                return self.team.handle_role_change(chat_id, user_id, member_id, role_code, message_id)
        if action.startswith(Action.TEAM_MEMBER_PREFIX):
            member_id = action[len(Action.TEAM_MEMBER_PREFIX):]
            return self.team.build_member_details(chat_id, user_id, member_id, message_id)

        # Jira task matching confirmation actions
        if action.startswith(Action.JIRA_CONFIRM_MATCH_PREFIX):
            parts = action[len(Action.JIRA_CONFIRM_MATCH_PREFIX):].split(":")
            if len(parts) == 2:
                task_idx, issue_key = int(parts[0]), parts[1]
                return self.daily.handle_jira_confirm(chat_id, user_id, task_idx, issue_key, message_id)
        if action.startswith(Action.JIRA_REJECT_MATCH_PREFIX):
            task_idx = int(action[len(Action.JIRA_REJECT_MATCH_PREFIX):])
            return self.daily.handle_jira_reject(chat_id, user_id, task_idx, message_id)
        if action.startswith(Action.JIRA_SELECT_TASK_PREFIX):
            parts = action[len(Action.JIRA_SELECT_TASK_PREFIX):].split(":")
            if len(parts) == 2:
                task_idx, issue_key = int(parts[0]), parts[1]
                return self.daily.handle_jira_confirm(chat_id, user_id, task_idx, issue_key, message_id)

        # Daily report action buttons (enhanced flow)
        if action.startswith(Action.DAILY_CREATE_BACKLOG_PREFIX):
            item_idx = action[len(Action.DAILY_CREATE_BACKLOG_PREFIX):]
            return self.daily.handle_daily_create_backlog(chat_id, user_id, int(item_idx) if item_idx.isdigit() else 0, message_id)
        if action.startswith(Action.DAILY_ADD_SPRINT_PREFIX):
            issue_key = action[len(Action.DAILY_ADD_SPRINT_PREFIX):]
            return self.daily.handle_daily_add_sprint(chat_id, user_id, issue_key, message_id)
        if action.startswith(Action.DAILY_CLOSE_ISSUE_PREFIX):
            issue_key = action[len(Action.DAILY_CLOSE_ISSUE_PREFIX):]
            return self.daily.handle_daily_close_issue(chat_id, user_id, issue_key, message_id)
        if action.startswith(Action.DAILY_IGNORE_PREFIX):
            item_id = action[len(Action.DAILY_IGNORE_PREFIX):]
            return self.daily.handle_daily_ignore(chat_id, user_id, item_id, message_id)
        if action.startswith(Action.DAILY_FIND_SIMILAR_PREFIX):
            item_idx = action[len(Action.DAILY_FIND_SIMILAR_PREFIX):]
            return self.daily.handle_daily_find_similar(chat_id, user_id, int(item_idx) if item_idx.isdigit() else 0, message_id)
        if action.startswith(Action.DAILY_REASSIGN_PREFIX):
            issue_key = action[len(Action.DAILY_REASSIGN_PREFIX):]
            return self.daily.handle_daily_reassign(chat_id, user_id, issue_key, message_id)

        # Guided daily flow actions
        if action == Action.DAILY_MODE_SELECT:
            return self.daily.handle_guided_daily_start(chat_id, user_id, message_id)
        if action == Action.DAILY_MODE_TEXT:
            return self.daily.handle_text_mode(chat_id, user_id, message_id)
        if action == Action.DAILY_MODE_TABS:
            return self.daily.handle_tabs_mode(chat_id, user_id, message_id)
        if action == Action.DAILY_SEND_ANYWAY:
            return self.daily.handle_text_mode(chat_id, user_id, message_id)
        
        # Tab-based daily flow actions
        if action == Action.DAILY_TAB_YESTERDAY:
            return self.daily.handle_tab_switch(chat_id, user_id, "yesterday", message_id)
        if action == Action.DAILY_TAB_TODAY:
            return self.daily.handle_tab_switch(chat_id, user_id, "today", message_id)
        if action == Action.DAILY_TAB_BLOCKERS:
            return self.daily.handle_tab_switch(chat_id, user_id, "blockers", message_id)
        if action == Action.DAILY_TAB_SKIP_SECTION:
            return self.daily.handle_tab_skip_section(chat_id, user_id, message_id)
        if action == Action.DAILY_TAB_CONFIRM:
            return self.daily.handle_tab_confirm(chat_id, user_id, message_id)
        if action.startswith(Action.DAILY_SELECT_YESTERDAY_PREFIX):
            issue_key = action[len(Action.DAILY_SELECT_YESTERDAY_PREFIX):]
            return self.daily.handle_guided_select_task(chat_id, user_id, "yesterday", issue_key, message_id)
        if action.startswith(Action.DAILY_SELECT_TODAY_PREFIX):
            issue_key = action[len(Action.DAILY_SELECT_TODAY_PREFIX):]
            return self.daily.handle_guided_select_task(chat_id, user_id, "today", issue_key, message_id)
        if action == Action.DAILY_STEP_YESTERDAY:
            return self.daily.handle_guided_step_yesterday(chat_id, user_id, message_id)
        if action == Action.DAILY_STEP_TODAY:
            return self.daily.handle_guided_step_today(chat_id, user_id, message_id)
        if action == Action.DAILY_STEP_BLOCKERS:
            return self.daily.handle_guided_step_blockers(chat_id, user_id, message_id)
        if action == Action.DAILY_BLOCKERS_NONE:
            return self.daily.handle_guided_blockers_none(chat_id, user_id, message_id)
        if action == Action.DAILY_BLOCKERS_HAVE:
            return self.daily.handle_guided_blockers_have(chat_id, user_id, message_id)
        if action == Action.DAILY_GUIDED_CONFIRM:
            return self.daily.handle_guided_confirm(chat_id, user_id, message_id)

        # Jira integration actions
        if action == Action.TEAM_JIRA_SETTINGS:
            return self.jira.build_jira_team_settings(chat_id, user_id, message_id)
        if action == Action.SETTINGS_JIRA:
            return self.jira.build_jira_link_screen(chat_id, user_id, message_id)
        if action == Action.JIRA_LINK:
            return self.jira.build_jira_link_prompt(chat_id, user_id, message_id)
        if action == Action.JIRA_UNLINK:
            return self.jira.handle_jira_unlink(chat_id, user_id, message_id)
        if action.startswith(Action.JIRA_SELECT_USER_PREFIX):
            account_id = action[len(Action.JIRA_SELECT_USER_PREFIX):]
            return self.jira.handle_jira_select_user(chat_id, user_id, account_id, message_id)
        if action == Action.JIRA_SETUP_URL:
            return self.jira.build_jira_setup_prompt(chat_id, user_id, "url", message_id)
        if action == Action.JIRA_DISCONNECT:
            return self.jira.handle_jira_disconnect(chat_id, user_id, message_id)
        if action.startswith(Action.JIRA_SETUP_PROJECT_PREFIX):
            project_key = action[len(Action.JIRA_SETUP_PROJECT_PREFIX):]
            return self.jira.handle_jira_select_project(chat_id, user_id, project_key, message_id)
        if action.startswith(Action.JIRA_SETUP_BOARD_PREFIX):
            board_id = int(action[len(Action.JIRA_SETUP_BOARD_PREFIX):])
            return self.jira.handle_jira_select_board(chat_id, user_id, board_id, message_id)
        if action.startswith(Action.JIRA_LINK_MEMBER_PREFIX):
            member_id = action[len(Action.JIRA_LINK_MEMBER_PREFIX):]
            return self.jira.build_jira_link_member_prompt(chat_id, user_id, member_id, message_id)

        # Sprint analytics
        if action == Action.SPRINT_INFO:
            return self.analytics.build_sprint_info(chat_id, user_id, message_id)
        if action == Action.SPRINT_TASKS:
            return self.analytics.build_sprint_tasks(chat_id, user_id, message_id)
        if action == Action.SPRINT_VELOCITY:
            return self.analytics.build_sprint_velocity(chat_id, user_id, message_id)

        # PO Digest (Epic-based analytics)
        if action == Action.PO_DIGEST:
            return self.analytics.build_po_digest(chat_id, user_id, message_id)
        if action == Action.PO_EPICS:
            return self.analytics.build_po_epics(chat_id, user_id, message_id)
        if action == Action.PO_FORECAST:
            return self.analytics.build_po_forecast(chat_id, user_id, message_id)
        if action == Action.PO_RISKS:
            return self.analytics.build_po_risks(chat_id, user_id, message_id)
        if action.startswith(Action.PO_EPIC_PREFIX):
            epic_key = action[len(Action.PO_EPIC_PREFIX):]
            return self.analytics.build_po_epic_details(chat_id, user_id, epic_key, message_id)

        # Reminder actions (from missing reports notification)
        if action.startswith(Action.REMINDER_SEND_ALL_PREFIX):
            team_key = action[len(Action.REMINDER_SEND_ALL_PREFIX):]
            return self._handle_reminder_send_all(chat_id, user_id, team_key, message_id)
        if action.startswith(Action.REMINDER_SHOW_REPORTED_PREFIX):
            team_key = action[len(Action.REMINDER_SHOW_REPORTED_PREFIX):]
            return self._handle_reminder_show_reported(chat_id, user_id, team_key, message_id)

        # Blocker actions (from escalation notification)
        if action.startswith(Action.BLOCKER_TAKE_PREFIX):
            blocker_id = int(action[len(Action.BLOCKER_TAKE_PREFIX):])
            return self._handle_blocker_action(chat_id, user_id, "take", blocker_id)
        if action.startswith(Action.BLOCKER_VIEW_PREFIX):
            blocker_id = int(action[len(Action.BLOCKER_VIEW_PREFIX):])
            return self._handle_blocker_action(chat_id, user_id, "view", blocker_id)
        if action.startswith(Action.BLOCKER_DISMISS_PREFIX):
            blocker_id = int(action[len(Action.BLOCKER_DISMISS_PREFIX):])
            return self._handle_blocker_action(chat_id, user_id, "dismiss", blocker_id)

        # Default: main menu
        return self._build_main_menu(chat_id, user_id, message_id)

    # ========================================================================
    # Entry Points
    # ========================================================================
    def handle_start(self, chat_id: int, user_id: str) -> Dict:
        """Handle /start command."""
        self._set_state(user_id, UIState.MENU_MAIN)
        return screen_start(chat_id)

    def handle_main_menu(self, chat_id: int, user_id: str) -> Dict:
        """Show main menu (new message)."""
        return self._build_main_menu(chat_id, user_id)

    def handle_prompt_daily(self, chat_id: int, user_id: str) -> Dict:
        """Show daily report prompt."""
        return self.daily.handle_prompt_daily(chat_id, user_id)

    def handle_confirm(self, chat_id: int, user_id: str) -> Dict:
        """Confirm daily report."""
        return self.daily.handle_confirm(chat_id, user_id)

    def handle_edit(self, chat_id: int, user_id: str) -> Dict:
        """Edit daily report."""
        return self.daily.handle_edit(chat_id, user_id)

    def handle_help(self, chat_id: int, user_id: str = None) -> Dict:
        """Show help screen."""
        is_teamlead = self._is_teamlead(user_id) if user_id else False
        return screen_help(chat_id, is_teamlead=is_teamlead)

    def handle_skip_today(self, chat_id: int, user_id: str) -> Dict:
        """Skip today's daily."""
        return self.daily.handle_skip_today(chat_id, user_id)

    def handle_invite_join(self, chat_id: int, user_id: str, team_id: str, token: str) -> Dict:
        """Handle invite join."""
        return self.team.handle_invite_join(chat_id, user_id, team_id, token)

    # ========================================================================
    # Screen Builders
    # ========================================================================
    def _build_main_menu(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build main menu screen."""
        self._set_state(user_id, UIState.MENU_MAIN)
        team_id = self._get_active_team(user_id)
        
        if not team_id:
            return self._with_message_id(screen_main_menu_no_team(chat_id), message_id)
        
        cfg = self.schedule_service.get_team_config(team_id)
        member = next((m for m in cfg.members if m.user_id == user_id), None)
        
        jira_connected = self._is_jira_connected(team_id)
        
        # Check if user has linked their Jira account
        jira_linked = False
        if jira_connected and member:
            jira_linked = bool(member.jira_account_id)
        
        # Check if display_name is not set (show warning in menu)
        display_name_missing = False
        if member and hasattr(member, 'has_display_name_set'):
            display_name_missing = not member.has_display_name_set()
        
        return self._with_message_id(
            screen_main_menu(
                chat_id=chat_id,
                team_name=cfg.name or cfg.team_id,
                role=member.role if member else "unknown",
                status=member.status if member else "unknown",
                participates=member.should_report if member else False,
                daily_time=cfg.daily_time,
                timezone_str=cfg.timezone,
                is_teamlead=self._is_teamlead(user_id),
                jira_connected=jira_connected,
                jira_linked=jira_linked,
                display_name_missing=display_name_missing,
            ),
            message_id
        )

    # ========================================================================
    # Create Team Handler
    # ========================================================================
    def _handle_create_team(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Handle team creation - user becomes teamlead."""
        import uuid
        
        # Generate unique team ID
        team_key = f"team_{user_id}_{uuid.uuid4().hex[:6]}"
        team_name = f"Команда {user_id}"
        
        try:
            cfg = self.schedule_service.create_team(
                team_id=team_key,
                name=team_name,
                lead_id=user_id,
                lead_should_report=True,
            )
            self._set_active_team(user_id, team_key)
            
            return self._with_message_id(
                screen_create_team_success(
                    chat_id=chat_id,
                    team_name=cfg.name,
                    member_count=len(cfg.members),
                    jira_connected=False,
                ),
                message_id
            )
        except ValueError as e:
            return self._error_response(chat_id, f"Ошибка создания команды: {e}", message_id)

    # ========================================================================
    # Onboarding Handlers
    # ========================================================================
    def _handle_onboard_name_tg(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Set display name to Telegram name during onboarding."""
        tg_data = self._tg_profile.get(user_id, {})
        name = tg_data.get("first_name", "")
        if tg_data.get("last_name"):
            name += " " + tg_data["last_name"]
        name = name.strip()[:50]
        
        if name:
            team_id = self._get_active_team(user_id)
            if team_id:
                self.schedule_service.set_display_name(team_id, user_id, name)
        
        # Go to next step: participation
        return self._with_message_id(screen_onboard_participate(chat_id), message_id)

    def _handle_onboard_name_username(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Set display name to @username during onboarding."""
        tg_data = self._tg_profile.get(user_id, {})
        username = tg_data.get("username")
        
        if username:
            team_id = self._get_active_team(user_id)
            if team_id:
                self.schedule_service.set_display_name(team_id, user_id, f"@{username}")
        
        # Go to next step: participation
        return self._with_message_id(screen_onboard_participate(chat_id), message_id)

    def _handle_onboard_name_enter(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Prompt user to enter name manually during onboarding."""
        self._set_state(user_id, UIState.ONBOARD_NAME_INPUT)
        return self._with_message_id(
            screen_display_name_prompt(chat_id, current_name=None),
            message_id
        )

    def _handle_onboard_name_skip(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Skip name setup during onboarding."""
        # Go to next step: participation
        return self._with_message_id(screen_onboard_participate(chat_id), message_id)

    def _handle_onboard_participate(self, chat_id: int, user_id: str, participate: bool, message_id: Optional[int] = None) -> Dict:
        """Set participation preference during onboarding."""
        team_id = self._get_active_team(user_id)
        if team_id:
            self.schedule_service.set_participation(team_id, user_id, should_report=participate)
        
        # Complete onboarding
        return self._with_message_id(screen_onboard_complete(chat_id), message_id)

    def _handle_onboard_name_text(self, chat_id: int, user_id: str, text: str) -> Dict:
        """Handle manually entered name during onboarding."""
        self._clear_state(user_id)
        
        name = text.strip()[:50]
        if name:
            team_id = self._get_active_team(user_id)
            if team_id:
                self.schedule_service.set_display_name(team_id, user_id, name)
        
        # Go to next step: participation
        return screen_onboard_participate(chat_id)

    def start_onboarding(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Start onboarding flow for new team member."""
        tg_data = self._tg_profile.get(user_id, {})
        tg_name = tg_data.get("first_name", "")
        if tg_data.get("last_name"):
            tg_name += " " + tg_data["last_name"]
        tg_name = tg_name.strip() or None
        tg_username = tg_data.get("username")
        
        return self._with_message_id(
            screen_onboard_name(chat_id, tg_name, tg_username),
            message_id
        )

    # ========================================================================
    # Reminder/Escalation Handlers
    # ========================================================================
    def _handle_reminder_send_all(
        self, chat_id: int, user_id: str, team_key: str, message_id: Optional[int] = None
    ) -> Dict:
        """Send reminders to all missing reporters."""
        from src.services.reminder_service import ReminderService
        
        reminder_service = ReminderService(
            SessionLocal=self.schedule_service.SessionLocal,
            send_notification=self._send_reminder_notification,
        )
        
        count = reminder_service.send_reminders_to_members(team_key)
        
        return {
            "chat_id": chat_id,
            "text": f"✅ Отправлено напоминаний: {count}",
            "callback_query_id": None,  # Will be set by bot
            "show_alert": True,
        }
    
    def _handle_reminder_show_reported(
        self, chat_id: int, user_id: str, team_key: str, message_id: Optional[int] = None
    ) -> Dict:
        """Show who has reported today."""
        from src.services.reminder_service import ReminderService
        
        reminder_service = ReminderService(
            SessionLocal=self.schedule_service.SessionLocal,
        )
        
        result = reminder_service.get_missing_reports(team_key)
        
        if result.reported:
            # Get names
            cfg = self.schedule_service.get_team_config(team_key)
            names = []
            for uid in result.reported:
                member = next((m for m in cfg.members if m.user_id == uid), None)
                if member:
                    names.append(member.display_name or member.tg_first_name or uid)
            
            text = f"✅ Отчитались ({len(result.reported)}):\n" + "\n".join(f"• {n}" for n in names)
        else:
            text = "Пока никто не отчитался"
        
        return {
            "chat_id": chat_id,
            "text": text,
            "callback_query_id": None,
            "show_alert": True,
        }
    
    def _handle_blocker_action(
        self, chat_id: int, user_id: str, action: str, blocker_id: int
    ) -> Dict:
        """Handle blocker action from escalation notification."""
        from src.services.escalation_service import EscalationService
        
        escalation_service = EscalationService(
            SessionLocal=self.schedule_service.SessionLocal,
        )
        
        result = escalation_service.handle_blocker_action(action, blocker_id, user_id)
        
        return {
            "chat_id": chat_id,
            "text": result.get("text", "Действие выполнено"),
            "callback_query_id": None,
            "show_alert": result.get("show_alert", False),
        }
    
    def _send_reminder_notification(self, chat_id: int, text: str, keyboard: dict) -> None:
        """Callback for sending reminder notifications."""
        # This will be called by ReminderService
        # The actual send happens through the bot's send mechanism
        pass


__all__ = ["TelegramHandlers"]
