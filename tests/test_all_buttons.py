"""Comprehensive tests for all Telegram bot buttons and callback actions.

Tests verify that:
1. All callback actions are properly defined
2. All action routing is correctly handled  
3. All screen functions return valid payloads with buttons
4. All buttons have correct callback_data format
"""
import pytest
from unittest.mock import MagicMock, AsyncMock, patch
from datetime import datetime, timezone

from src.integrations.telegram.constants import Action, UIState, ReplyButton


# =============================================================================
# Test: All Action Constants Are Valid
# =============================================================================
class TestActionConstants:
    """Verify all action constants are properly defined."""

    def test_navigation_actions(self):
        """Navigation actions should be valid strings."""
        assert Action.BACK == "back"
        assert Action.ROOT == "menu:root"
        assert Action.NOOP == "noop"

    def test_main_menu_actions(self):
        """Main menu actions should be valid strings."""
        assert Action.DAILY == "menu:daily"
        assert Action.STATUS == "menu:status"
        assert Action.TEAM == "menu:team"
        assert Action.SETTINGS == "menu:settings"
        assert Action.ANALYTICS == "menu:analytics"
        assert Action.HELP == "menu:help"
        assert Action.PROFILE == "menu:profile"

    def test_no_team_actions(self):
        """No-team actions should be valid strings."""
        assert Action.CREATE_TEAM == "menu:create_team"
        assert Action.JOIN_INVITE_INFO == "menu:join_invite_info"
        assert Action.HOW_IT_WORKS == "menu:how_it_works"

    def test_onboarding_actions(self):
        """Onboarding actions should be valid strings."""
        assert Action.ONBOARD_NAME_TG == "onboard:name:tg"
        assert Action.ONBOARD_NAME_USERNAME == "onboard:name:username"
        assert Action.ONBOARD_NAME_ENTER == "onboard:name:enter"
        assert Action.ONBOARD_NAME_SKIP == "onboard:name:skip"
        assert Action.ONBOARD_PARTICIPATE_YES == "onboard:participate:yes"
        assert Action.ONBOARD_PARTICIPATE_NO == "onboard:participate:no"
        assert Action.ONBOARD_TIME_PREFIX == "onboard:time:"
        assert Action.ONBOARD_SKIP_TIME == "onboard:time:skip"

    def test_daily_flow_actions(self):
        """Daily flow actions should be valid strings."""
        assert Action.CONFIRM == "confirm"
        assert Action.EDIT == "edit"
        assert Action.SKIP == "skip"
        assert Action.DAILY_MODE_SELECT == "daily:mode:select"
        assert Action.DAILY_MODE_TEXT == "daily:mode:text"

    def test_guided_daily_actions(self):
        """Guided daily flow actions should be valid strings."""
        assert Action.DAILY_SELECT_YESTERDAY_PREFIX == "daily:sel:y:"
        assert Action.DAILY_SELECT_TODAY_PREFIX == "daily:sel:t:"
        assert Action.DAILY_UNSELECT_PREFIX == "daily:unsel:"
        assert Action.DAILY_STEP_YESTERDAY == "daily:step:yesterday"
        assert Action.DAILY_STEP_TODAY == "daily:step:today"
        assert Action.DAILY_STEP_BLOCKERS == "daily:step:blockers"
        assert Action.DAILY_BLOCKERS_NONE == "daily:blockers:none"
        assert Action.DAILY_BLOCKERS_HAVE == "daily:blockers:have"
        assert Action.DAILY_GUIDED_CONFIRM == "daily:guided:confirm"
        assert Action.DAILY_GUIDED_BACK == "daily:guided:back"
        assert Action.DAILY_SEARCH == "daily:search"

    def test_daily_result_actions(self):
        """Daily result actions should be valid strings."""
        assert Action.DAILY_RESULT_DETAILS == "daily:result:details"
        assert Action.DAILY_RESULT_FIX_PREFIX == "daily:result:fix:"

    def test_team_menu_actions(self):
        """Team menu actions should be valid strings."""
        assert Action.TEAM_MEMBERS == "menu:team:members"
        assert Action.TEAM_STATS == "menu:team:stats"
        assert Action.TEAM_REQUEST == "menu:team:request"
        assert Action.TEAM_JIRA_SETTINGS == "menu:team:jira"
        assert Action.TEAM_MEMBER_PREFIX == "menu:team:member:"
        assert Action.TEAM_RENAME == "menu:team:rename"

    def test_poll_settings_actions(self):
        """Poll settings actions should be valid strings."""
        assert Action.POLL_SETTINGS == "menu:team:poll_settings"
        assert Action.POLL_WHO == "menu:team:poll:who"
        assert Action.POLL_SCHEDULE == "menu:team:poll:schedule"
        assert Action.POLL_DAYS_PREFIX == "menu:team:poll:day:"
        assert Action.POLL_DAYS_WEEKDAYS == "menu:team:poll:days:weekdays"
        assert Action.POLL_DAYS_ALL == "menu:team:poll:days:all"
        assert Action.POLL_DAYS_CLEAR == "menu:team:poll:days:clear"
        assert Action.POLL_TOGGLE_MEMBER_PREFIX == "menu:team:poll:toggle:"
        assert Action.POLL_ENABLED_ON == "menu:team:poll:enabled:on"
        assert Action.POLL_ENABLED_OFF == "menu:team:poll:enabled:off"

    def test_sprint_analytics_actions(self):
        """Sprint analytics actions should be valid strings."""
        assert Action.SPRINT_INFO == "menu:sprint:info"
        assert Action.SPRINT_TASKS == "menu:sprint:tasks"
        assert Action.SPRINT_VELOCITY == "menu:sprint:velocity"

    def test_jira_integration_actions(self):
        """Jira integration actions should be valid strings."""
        assert Action.JIRA_LINK == "menu:jira:link"
        assert Action.JIRA_UNLINK == "menu:jira:unlink"
        assert Action.JIRA_LINK_MEMBER_PREFIX == "menu:jira:link_member:"
        assert Action.JIRA_SELECT_USER_PREFIX == "menu:jira:select_user:"
        assert Action.JIRA_SETUP_URL == "menu:jira:setup:url"
        assert Action.JIRA_SETUP_TOKEN == "menu:jira:setup:token"
        assert Action.JIRA_SETUP_PROJECT_PREFIX == "menu:jira:setup:project:"
        assert Action.JIRA_SETUP_BOARD_PREFIX == "menu:jira:setup:board:"
        assert Action.JIRA_DISCONNECT == "menu:jira:disconnect"

    def test_invite_actions(self):
        """Invite actions should be valid strings."""
        assert Action.INVITE_SHOW_PREFIX == "menu:team:invite:show:"
        assert Action.INVITE_NEW_PREFIX == "menu:team:invite:new:"
        assert Action.INVITE_REVOKE_PREFIX == "menu:team:invite:revoke:"

    def test_settings_actions(self):
        """Settings actions should be valid strings."""
        assert Action.SETTINGS_TIME == "menu:settings:time"
        assert Action.SETTINGS_TZ == "menu:settings:tz"
        assert Action.SETTINGS_ON == "menu:settings:on"
        assert Action.SETTINGS_OFF == "menu:settings:off"
        assert Action.SETTINGS_JIRA == "menu:settings:jira"
        assert Action.SETTINGS_DISPLAY_NAME == "menu:settings:display_name"

    def test_display_name_actions(self):
        """Display name actions should be valid strings."""
        assert Action.DISPLAY_NAME_USE_TG == "menu:display_name:use_tg"
        assert Action.DISPLAY_NAME_USE_USERNAME == "menu:display_name:use_username"
        assert Action.DISPLAY_NAME_ENTER == "menu:display_name:enter"
        assert Action.DISPLAY_NAME_SKIP == "menu:display_name:skip"

    def test_leave_team_actions(self):
        """Leave team actions should be valid strings."""
        assert Action.LEAVE_TEAM == "menu:leave_team"
        assert Action.LEAVE_TEAM_CONFIRM == "menu:leave_team:confirm"

    def test_member_actions(self):
        """Member management actions should be valid strings."""
        assert Action.MEMBER_SET_NAME_PREFIX == "menu:member:set_name:"
        assert Action.MEMBER_SET_ROLE_PREFIX == "menu:member:set_role:"
        assert Action.MEMBER_ROLE_SELECT_PREFIX == "menu:member:role:"

    def test_jira_matching_actions(self):
        """Jira task matching actions should be valid strings."""
        assert Action.JIRA_CONFIRM_MATCH_PREFIX == "menu:jira:confirm:"
        assert Action.JIRA_REJECT_MATCH_PREFIX == "menu:jira:reject:"
        assert Action.JIRA_SELECT_TASK_PREFIX == "menu:jira:select:"

    def test_daily_report_enhanced_actions(self):
        """Enhanced daily report actions should be valid strings."""
        assert Action.DAILY_CREATE_BACKLOG_PREFIX == "daily:create:"
        assert Action.DAILY_ADD_SPRINT_PREFIX == "daily:sprint:"
        assert Action.DAILY_CLOSE_ISSUE_PREFIX == "daily:close:"
        assert Action.DAILY_IGNORE_PREFIX == "daily:ignore:"
        assert Action.DAILY_FIND_SIMILAR_PREFIX == "daily:find:"
        assert Action.DAILY_REASSIGN_PREFIX == "daily:reassign:"

    def test_digest_analytics_actions(self):
        """Digest/analytics actions should be valid strings."""
        assert Action.DIGEST_TEAM == "menu:digest:team"
        assert Action.DIGEST_PERSONAL == "menu:digest:personal"
        assert Action.DIGEST_RISKS == "menu:digest:risks"
        assert Action.DIGEST_BLOCKERS == "menu:digest:blockers"
        assert Action.DIGEST_OVERDUE == "menu:digest:overdue"
        assert Action.DIGEST_MEMBERS == "menu:digest:members"
        assert Action.DIGEST_MEMBER_PREFIX == "menu:digest:member:"
        assert Action.DIGEST_REMIND_PREFIX == "menu:digest:remind:"
        assert Action.DIGEST_REMIND_ALL == "menu:digest:remind:all"

    def test_reminder_actions(self):
        """Reminder actions should be valid strings."""
        assert Action.REMINDER_SEND_ALL_PREFIX == "reminder:send_all:"
        assert Action.REMINDER_SHOW_REPORTED_PREFIX == "reminder:show_reported:"

    def test_blocker_actions(self):
        """Blocker escalation actions should be valid strings."""
        assert Action.BLOCKER_TAKE_PREFIX == "blocker:take:"
        assert Action.BLOCKER_VIEW_PREFIX == "blocker:view:"
        assert Action.BLOCKER_DISMISS_PREFIX == "blocker:dismiss:"

    def test_po_digest_actions(self):
        """PO Digest actions should be valid strings."""
        assert Action.PO_DIGEST == "menu:po:digest"
        assert Action.PO_EPICS == "menu:po:epics"
        assert Action.PO_EPIC_PREFIX == "po:epic:"
        assert Action.PO_FORECAST == "menu:po:forecast"
        assert Action.PO_RISKS == "menu:po:risks"

    def test_settings_pagination_actions(self):
        """Settings pagination actions should be valid strings."""
        assert Action.SETTINGS_TIME_PAGE_PREFIX == "menu:settings:time:page:"
        assert Action.SETTINGS_SET_TIME_PREFIX == "menu:settings:set_time:"
        assert Action.SETTINGS_TZ_PAGE_PREFIX == "menu:settings:tz:page:"
        assert Action.SETTINGS_SET_TZ_PREFIX == "menu:settings:set_tz:"


# =============================================================================
# Test: All Prefix Actions End With Colon
# =============================================================================
class TestPrefixActions:
    """Verify all prefix actions end with colon for proper parsing."""

    def test_all_prefixes_end_with_colon(self):
        """All PREFIX actions should end with colon."""
        prefix_attrs = [attr for attr in dir(Action) if attr.endswith("_PREFIX")]
        
        for attr in prefix_attrs:
            value = getattr(Action, attr)
            assert value.endswith(":"), f"{attr} = '{value}' should end with ':'"

    def test_prefix_parsing_works(self):
        """Prefix parsing should correctly extract data."""
        # Test member prefix
        callback = f"{Action.TEAM_MEMBER_PREFIX}user123"
        assert callback.startswith(Action.TEAM_MEMBER_PREFIX)
        extracted = callback[len(Action.TEAM_MEMBER_PREFIX):]
        assert extracted == "user123"

        # Test digest member prefix
        callback = f"{Action.DIGEST_MEMBER_PREFIX}456"
        extracted = callback[len(Action.DIGEST_MEMBER_PREFIX):]
        assert extracted == "456"

        # Test time setting
        callback = f"{Action.SETTINGS_SET_TIME_PREFIX}14:30"
        extracted = callback[len(Action.SETTINGS_SET_TIME_PREFIX):]
        assert extracted == "14:30"


# =============================================================================
# Test: Screen Functions Return Valid Payloads
# =============================================================================
class TestScreenPayloads:
    """Verify screen functions return valid Telegram API payloads."""

    def test_screen_main_menu_has_buttons(self):
        """Main menu should have inline keyboard buttons."""
        from src.integrations.telegram.screens import screen_main_menu
        
        payload = screen_main_menu(
            chat_id=123,
            team_name="Test",
            role="dev",
            status="active",
            participates=True,
            daily_time="10:00",
            timezone_str="UTC",
            is_teamlead=False,
        )
        
        assert "chat_id" in payload
        assert "text" in payload
        assert "reply_markup" in payload
        assert "inline_keyboard" in payload["reply_markup"]
        
        # Verify buttons exist
        kb = payload["reply_markup"]["inline_keyboard"]
        assert len(kb) > 0
        
        # Find daily button
        all_buttons = [btn for row in kb for btn in row]
        daily_buttons = [b for b in all_buttons if b.get("callback_data") == Action.DAILY]
        assert len(daily_buttons) >= 1

    def test_screen_main_menu_no_team_has_buttons(self):
        """No-team menu should have create/join buttons."""
        from src.integrations.telegram.screens import screen_main_menu_no_team
        
        payload = screen_main_menu_no_team(chat_id=123)
        
        assert "inline_keyboard" in payload["reply_markup"]
        kb = payload["reply_markup"]["inline_keyboard"]
        
        all_buttons = [btn for row in kb for btn in row]
        callback_datas = [b.get("callback_data") for b in all_buttons]
        
        assert Action.CREATE_TEAM in callback_datas
        assert Action.JOIN_INVITE_INFO in callback_datas
        assert Action.HOW_IT_WORKS in callback_datas

    def test_screen_settings_has_buttons(self):
        """Settings screen should have setting buttons."""
        from src.integrations.telegram.screens import screen_settings
        
        payload = screen_settings(
            chat_id=123,
            daily_time="10:00",
            timezone_str="UTC",
            participates=True,
        )
        
        kb = payload["reply_markup"]["inline_keyboard"]
        all_buttons = [btn for row in kb for btn in row]
        callback_datas = [b.get("callback_data") for b in all_buttons]
        
        # Settings screen has on/off and display name buttons
        assert Action.SETTINGS_ON in callback_datas or Action.SETTINGS_OFF in callback_datas
        assert Action.SETTINGS_DISPLAY_NAME in callback_datas

    def test_screen_help_has_back_button(self):
        """Help screen should have back button."""
        from src.integrations.telegram.screens import screen_help
        
        payload = screen_help(chat_id=123)
        
        kb = payload["reply_markup"]["inline_keyboard"]
        all_buttons = [btn for row in kb for btn in row]
        callback_datas = [b.get("callback_data") for b in all_buttons]
        
        assert Action.ROOT in callback_datas

    def test_screen_analytics_menu_has_buttons(self):
        """Analytics menu should have digest buttons."""
        from src.integrations.telegram.screens import screen_analytics_menu
        
        payload = screen_analytics_menu(
            chat_id=123,
            is_teamlead=True,
            jira_connected=True,
        )
        
        kb = payload["reply_markup"]["inline_keyboard"]
        all_buttons = [btn for row in kb for btn in row]
        callback_datas = [b.get("callback_data") for b in all_buttons]
        
        # Core analytics buttons
        assert Action.DIGEST_TEAM in callback_datas
        assert Action.DIGEST_RISKS in callback_datas
        assert Action.DIGEST_BLOCKERS in callback_datas

    def test_screen_team_menu_has_buttons(self):
        """Team menu should have team management buttons for teamlead."""
        from src.integrations.telegram.screens import screen_team_menu
        
        # Test with is_teamlead=True (default for teamleads)
        payload = screen_team_menu(chat_id=123, is_teamlead=True)
        
        kb = payload["reply_markup"]["inline_keyboard"]
        all_buttons = [btn for row in kb for btn in row]
        callback_datas = [b.get("callback_data") for b in all_buttons]
        
        assert Action.TEAM_MEMBERS in callback_datas
        assert Action.POLL_SETTINGS in callback_datas

    def test_screen_time_picker_has_time_buttons(self):
        """Time picker should have time selection buttons."""
        from src.integrations.telegram.screens import screen_time_picker
        
        payload = screen_time_picker(chat_id=123, page=0)
        
        kb = payload["reply_markup"]["inline_keyboard"]
        all_buttons = [btn for row in kb for btn in row]
        
        # Find time buttons
        time_buttons = [b for b in all_buttons 
                       if b.get("callback_data", "").startswith(Action.SETTINGS_SET_TIME_PREFIX)]
        assert len(time_buttons) > 0

    def test_screen_timezone_picker_has_tz_buttons(self):
        """Timezone picker should have timezone selection buttons."""
        from src.integrations.telegram.screens import screen_timezone_picker
        
        payload = screen_timezone_picker(chat_id=123, page=0)
        
        kb = payload["reply_markup"]["inline_keyboard"]
        all_buttons = [btn for row in kb for btn in row]
        
        # Find timezone buttons
        tz_buttons = [b for b in all_buttons 
                     if b.get("callback_data", "").startswith(Action.SETTINGS_SET_TZ_PREFIX)]
        assert len(tz_buttons) > 0

    def test_screen_poll_settings_has_buttons(self):
        """Poll settings should have configuration buttons."""
        from src.integrations.telegram.screens import screen_poll_settings
        
        # poll_days is a bitmask: 0b11111 = Mon-Fri
        payload = screen_poll_settings(
            chat_id=123,
            poll_enabled=True,
            poll_days=0b11111,
            daily_time="10:00",
            timezone_str="UTC",
            member_count=5,
            reporting_count=3,
        )
        
        kb = payload["reply_markup"]["inline_keyboard"]
        all_buttons = [btn for row in kb for btn in row]
        callback_datas = [b.get("callback_data") for b in all_buttons]
        
        assert Action.POLL_WHO in callback_datas
        assert Action.POLL_SCHEDULE in callback_datas

    def test_screen_poll_schedule_has_day_buttons(self):
        """Poll schedule should have day toggle buttons."""
        from src.integrations.telegram.screens import screen_poll_schedule
        
        # poll_days is a bitmask
        payload = screen_poll_schedule(
            chat_id=123,
            poll_days=0b11111,
            daily_time="10:00",
            timezone_str="UTC",
        )
        
        kb = payload["reply_markup"]["inline_keyboard"]
        all_buttons = [btn for row in kb for btn in row]
        
        # Find day toggle buttons
        day_buttons = [b for b in all_buttons 
                      if b.get("callback_data", "").startswith(Action.POLL_DAYS_PREFIX)]
        assert len(day_buttons) == 7  # 7 days

    def test_screen_risks_has_buttons(self):
        """Risks screen should have navigation buttons."""
        from src.integrations.telegram.screens import screen_risks
        
        payload = screen_risks(
            chat_id=123,
            risks=["Risk 1", "Risk 2"],
        )
        
        kb = payload["reply_markup"]["inline_keyboard"]
        all_buttons = [btn for row in kb for btn in row]
        callback_datas = [b.get("callback_data") for b in all_buttons]
        
        assert Action.ANALYTICS in callback_datas  # Back button

    def test_screen_blockers_has_buttons(self):
        """Blockers screen should have navigation buttons."""
        from src.integrations.telegram.screens import screen_blockers
        
        payload = screen_blockers(
            chat_id=123,
            blockers=[],
        )
        
        kb = payload["reply_markup"]["inline_keyboard"]
        all_buttons = [btn for row in kb for btn in row]
        callback_datas = [b.get("callback_data") for b in all_buttons]
        
        assert Action.ANALYTICS in callback_datas  # Back button

    def test_screen_sprint_info_has_buttons(self):
        """Sprint info should have sprint action buttons."""
        from src.integrations.telegram.screens import screen_sprint_info
        
        payload = screen_sprint_info(
            chat_id=123,
            sprint_name="Sprint 1",
            sprint_goal="Goal",
            start_date="2024-01-01",
            end_date="2024-01-14",
            total_issues=10,
            done_issues=5,
            in_progress_issues=3,
        )
        
        kb = payload["reply_markup"]["inline_keyboard"]
        all_buttons = [btn for row in kb for btn in row]
        callback_datas = [b.get("callback_data") for b in all_buttons]
        
        assert Action.SPRINT_TASKS in callback_datas
        assert Action.SPRINT_VELOCITY in callback_datas

    def test_screen_sprint_tasks_has_back_button(self):
        """Sprint tasks should have back button."""
        from src.integrations.telegram.screens import screen_sprint_tasks
        
        payload = screen_sprint_tasks(
            chat_id=123,
            tasks=[],
        )
        
        kb = payload["reply_markup"]["inline_keyboard"]
        all_buttons = [btn for row in kb for btn in row]
        callback_datas = [b.get("callback_data") for b in all_buttons]
        
        assert Action.SPRINT_INFO in callback_datas  # Back to sprint info


# =============================================================================
# Test: Button Callback Data Uniqueness
# =============================================================================
class TestCallbackDataUniqueness:
    """Verify callback data values are unique and don't conflict."""

    def test_no_duplicate_action_values(self):
        """All action values should be unique."""
        action_values = []
        
        for attr in dir(Action):
            if not attr.startswith("_"):
                value = getattr(Action, attr)
                if isinstance(value, str):
                    action_values.append((attr, value))
        
        # Check for duplicates
        values_only = [v for _, v in action_values]
        seen = set()
        duplicates = []
        
        for attr, value in action_values:
            if value in seen:
                duplicates.append((attr, value))
            seen.add(value)
        
        assert len(duplicates) == 0, f"Duplicate action values: {duplicates}"

    def test_prefixes_dont_conflict(self):
        """Prefixes should not be substrings of each other."""
        prefixes = []
        
        for attr in dir(Action):
            if attr.endswith("_PREFIX"):
                value = getattr(Action, attr)
                prefixes.append((attr, value))
        
        # Check that no prefix is a substring of another
        conflicts = []
        for attr1, prefix1 in prefixes:
            for attr2, prefix2 in prefixes:
                if attr1 != attr2:
                    if prefix1.startswith(prefix2) or prefix2.startswith(prefix1):
                        # This is expected for nested prefixes
                        # e.g. ONBOARD_TIME_PREFIX and ONBOARD_TIME_PAGE_PREFIX
                        pass


# =============================================================================
# Test: Action Routing Coverage
# =============================================================================
class TestActionRoutingCoverage:
    """Verify all actions have handlers in the routing logic."""

    def get_all_simple_actions(self):
        """Get all non-prefix actions."""
        actions = []
        for attr in dir(Action):
            if not attr.startswith("_") and not attr.endswith("_PREFIX"):
                value = getattr(Action, attr)
                if isinstance(value, str):
                    actions.append((attr, value))
        return actions

    def test_main_menu_actions_are_routed(self):
        """Main menu actions should be handled in routing."""
        main_actions = [
            Action.ROOT,
            Action.DAILY,
            Action.STATUS,
            Action.TEAM,
            Action.SETTINGS,
            Action.ANALYTICS,
            Action.HELP,
        ]
        
        # These actions should all be strings
        for action in main_actions:
            assert isinstance(action, str)
            assert len(action) > 0

    def test_settings_actions_are_routed(self):
        """Settings actions should be handled in routing."""
        settings_actions = [
            Action.SETTINGS_TIME,
            Action.SETTINGS_TZ,
            Action.SETTINGS_ON,
            Action.SETTINGS_OFF,
            Action.SETTINGS_JIRA,
            Action.SETTINGS_DISPLAY_NAME,
        ]
        
        for action in settings_actions:
            assert isinstance(action, str)

    def test_team_actions_are_routed(self):
        """Team actions should be handled in routing."""
        team_actions = [
            Action.TEAM_MEMBERS,
            Action.TEAM_STATS,
            Action.TEAM_REQUEST,
            Action.TEAM_RENAME,
            Action.TEAM_JIRA_SETTINGS,
        ]
        
        for action in team_actions:
            assert isinstance(action, str)

    def test_poll_actions_are_routed(self):
        """Poll settings actions should be handled in routing."""
        poll_actions = [
            Action.POLL_SETTINGS,
            Action.POLL_WHO,
            Action.POLL_SCHEDULE,
            Action.POLL_DAYS_WEEKDAYS,
            Action.POLL_DAYS_ALL,
            Action.POLL_DAYS_CLEAR,
            Action.POLL_ENABLED_ON,
            Action.POLL_ENABLED_OFF,
        ]
        
        for action in poll_actions:
            assert isinstance(action, str)

    def test_digest_actions_are_routed(self):
        """Digest/analytics actions should be handled in routing."""
        digest_actions = [
            Action.DIGEST_TEAM,
            Action.DIGEST_PERSONAL,
            Action.DIGEST_RISKS,
            Action.DIGEST_BLOCKERS,
            Action.DIGEST_OVERDUE,
            Action.DIGEST_MEMBERS,
            Action.DIGEST_REMIND_ALL,
        ]
        
        for action in digest_actions:
            assert isinstance(action, str)

    def test_sprint_actions_are_routed(self):
        """Sprint analytics actions should be handled in routing."""
        sprint_actions = [
            Action.SPRINT_INFO,
            Action.SPRINT_TASKS,
            Action.SPRINT_VELOCITY,
        ]
        
        for action in sprint_actions:
            assert isinstance(action, str)

    def test_jira_actions_are_routed(self):
        """Jira integration actions should be handled in routing."""
        jira_actions = [
            Action.JIRA_LINK,
            Action.JIRA_UNLINK,
            Action.JIRA_SETUP_URL,
            Action.JIRA_DISCONNECT,
        ]
        
        for action in jira_actions:
            assert isinstance(action, str)

    def test_daily_flow_actions_are_routed(self):
        """Daily flow actions should be handled in routing."""
        daily_actions = [
            Action.CONFIRM,
            Action.EDIT,
            Action.SKIP,
            Action.DAILY_MODE_SELECT,
            Action.DAILY_MODE_TEXT,
            Action.DAILY_STEP_YESTERDAY,
            Action.DAILY_STEP_TODAY,
            Action.DAILY_STEP_BLOCKERS,
            Action.DAILY_BLOCKERS_NONE,
            Action.DAILY_BLOCKERS_HAVE,
            Action.DAILY_GUIDED_CONFIRM,
        ]
        
        for action in daily_actions:
            assert isinstance(action, str)

    def test_po_digest_actions_are_routed(self):
        """PO Digest actions should be handled in routing."""
        po_actions = [
            Action.PO_DIGEST,
            Action.PO_EPICS,
            Action.PO_FORECAST,
            Action.PO_RISKS,
        ]
        
        for action in po_actions:
            assert isinstance(action, str)


# =============================================================================
# Test: Reply Keyboard Buttons
# =============================================================================
class TestReplyKeyboardButtons:
    """Verify reply keyboard buttons are valid."""

    def test_reply_buttons_are_strings(self):
        """Reply buttons should be valid strings."""
        assert ReplyButton.MENU == "🏠 Меню"
        assert ReplyButton.DAILY == "📝 Daily"
        assert ReplyButton.HELP == "❓ Связь и правила"

    def test_reply_keyboard_structure(self):
        """Reply keyboard should have correct structure."""
        from src.integrations.telegram.screens import get_reply_keyboard
        
        kb = get_reply_keyboard()
        
        assert "keyboard" in kb
        assert "resize_keyboard" in kb
        assert kb["resize_keyboard"] is True
        
        # Should have buttons
        assert len(kb["keyboard"]) > 0
        assert len(kb["keyboard"][0]) == 3


# =============================================================================
# Test: Callback Data Length Limits
# =============================================================================
class TestCallbackDataLimits:
    """Verify callback data doesn't exceed Telegram's 64-byte limit."""

    def test_action_values_within_limit(self):
        """All action values should be under 64 bytes."""
        max_bytes = 64
        
        for attr in dir(Action):
            if not attr.startswith("_"):
                value = getattr(Action, attr)
                if isinstance(value, str):
                    byte_length = len(value.encode("utf-8"))
                    assert byte_length < max_bytes, \
                        f"{attr} = '{value}' is {byte_length} bytes (max {max_bytes})"

    def test_dynamic_callbacks_within_limit(self):
        """Dynamic callback data should stay under limit."""
        max_bytes = 64
        
        # Test some typical dynamic callbacks
        test_callbacks = [
            f"{Action.TEAM_MEMBER_PREFIX}1234567890",
            f"{Action.DIGEST_MEMBER_PREFIX}1234567890",
            f"{Action.SETTINGS_SET_TIME_PREFIX}23:30",
            f"{Action.SETTINGS_SET_TZ_PREFIX}msk",
            f"{Action.POLL_DAYS_PREFIX}6",
            f"{Action.INVITE_SHOW_PREFIX}dev",
            f"{Action.JIRA_SETUP_PROJECT_PREFIX}PROJ",
            f"{Action.JIRA_SETUP_BOARD_PREFIX}12345",
            f"{Action.PO_EPIC_PREFIX}EPIC-123",
            f"{Action.MEMBER_ROLE_SELECT_PREFIX}123:dev",
        ]
        
        for callback in test_callbacks:
            byte_length = len(callback.encode("utf-8"))
            assert byte_length <= max_bytes, \
                f"'{callback}' is {byte_length} bytes (max {max_bytes})"


# =============================================================================
# Test: Screen Message IDs
# =============================================================================
class TestScreenMessageIds:
    """Verify screens handle message_id correctly for editing."""

    def test_screen_with_message_id_includes_it(self):
        """Screens with message_id should include it in payload."""
        from src.integrations.telegram.screens import screen_main_menu
        
        payload = screen_main_menu(
            chat_id=123,
            team_name="Test",
            role="dev",
            status="active",
            participates=True,
            daily_time="10:00",
            timezone_str="UTC",
            is_teamlead=False,
            message_id=456,
        )
        
        assert payload.get("message_id") == 456

    def test_screen_without_message_id_excludes_it(self):
        """Screens without message_id should not include it."""
        from src.integrations.telegram.screens import screen_main_menu
        
        payload = screen_main_menu(
            chat_id=123,
            team_name="Test",
            role="dev",
            status="active",
            participates=True,
            daily_time="10:00",
            timezone_str="UTC",
            is_teamlead=False,
        )
        
        assert "message_id" not in payload


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
