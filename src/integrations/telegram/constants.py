"""Telegram UI constants and callback action definitions."""
from __future__ import annotations

from typing import Final


# ============================================================================
# UI States (FSM)
# ============================================================================
class UIState:
    MENU_MAIN: Final[str] = "menu_main"
    AWAIT_DAILY: Final[str] = "await_daily_text"
    MENU_SETTINGS: Final[str] = "menu_settings"
    SET_TIME: Final[str] = "settings_set_time"
    SET_TZ: Final[str] = "settings_set_timezone"
    MENU_TEAM: Final[str] = "menu_team"
    
    # Guided daily flow states
    DAILY_MODE_SELECT: Final[str] = "daily_mode_select"
    DAILY_SELECT_YESTERDAY: Final[str] = "daily_select_yesterday"
    DAILY_SELECT_TODAY: Final[str] = "daily_select_today"
    DAILY_BLOCKERS: Final[str] = "daily_blockers"
    DAILY_BLOCKER_TEXT: Final[str] = "daily_blocker_text"
    DAILY_CONFIRM: Final[str] = "daily_confirm"
    DAILY_SEARCH: Final[str] = "daily_search"
    
    # Tab-based daily flow states (free text with tabs)
    DAILY_TAB_YESTERDAY: Final[str] = "daily_tab_yesterday"
    DAILY_TAB_TODAY: Final[str] = "daily_tab_today"
    DAILY_TAB_BLOCKERS: Final[str] = "daily_tab_blockers"
    DAILY_TAB_CONFIRM: Final[str] = "daily_tab_confirm"
    
    # Display name onboarding state
    DISPLAY_NAME_ENTER: Final[str] = "display_name_enter"
    
    # Onboarding flow states
    ONBOARD_NAME: Final[str] = "onboard_name"
    ONBOARD_NAME_INPUT: Final[str] = "onboard_name_input"
    ONBOARD_PARTICIPATE: Final[str] = "onboard_participate"
    ONBOARD_TIME: Final[str] = "onboard_time"
    
    # Team rename state
    TEAM_RENAME_INPUT: Final[str] = "team_rename_input"
    
    # Time/TZ picker context (where to return after selection)
    PICKER_FROM_SETTINGS: Final[str] = "picker_from_settings"
    PICKER_FROM_SCHEDULE: Final[str] = "picker_from_schedule"


# ============================================================================
# Callback Actions
# ============================================================================
class Action:
    # Navigation
    BACK: Final[str] = "back"
    ROOT: Final[str] = "menu:root"
    NOOP: Final[str] = "noop"
    
    # Main menu
    DAILY: Final[str] = "menu:daily"
    STATUS: Final[str] = "menu:status"
    TEAM: Final[str] = "menu:team"
    SETTINGS: Final[str] = "menu:settings"
    ANALYTICS: Final[str] = "menu:analytics"
    HELP: Final[str] = "menu:help"
    PROFILE: Final[str] = "menu:profile"
    
    # Help submenu
    HELP_RULES: Final[str] = "help:rules"
    HELP_ROLE_TEAMLEAD: Final[str] = "help:role:teamlead"
    HELP_ROLE_DEV: Final[str] = "help:role:dev"
    HELP_ROLE_QA: Final[str] = "help:role:qa"
    
    # No-team actions (new user without team)
    CREATE_TEAM: Final[str] = "menu:create_team"
    JOIN_INVITE_INFO: Final[str] = "menu:join_invite_info"
    HOW_IT_WORKS: Final[str] = "menu:how_it_works"
    
    # Onboarding steps (after invite join)
    ONBOARD_NAME_TG: Final[str] = "onboard:name:tg"
    ONBOARD_NAME_USERNAME: Final[str] = "onboard:name:username"
    ONBOARD_NAME_ENTER: Final[str] = "onboard:name:enter"
    ONBOARD_NAME_SKIP: Final[str] = "onboard:name:skip"
    ONBOARD_PARTICIPATE_YES: Final[str] = "onboard:participate:yes"
    ONBOARD_PARTICIPATE_NO: Final[str] = "onboard:participate:no"
    ONBOARD_TIME_PREFIX: Final[str] = "onboard:time:"
    ONBOARD_TIME_PAGE_PREFIX: Final[str] = "onboard:time:page:"
    ONBOARD_SKIP_TIME: Final[str] = "onboard:time:skip"
    
    # Daily flow
    CONFIRM: Final[str] = "confirm"
    EDIT: Final[str] = "edit"
    SKIP: Final[str] = "skip"
    
    # Daily mode selection
    DAILY_MODE_SELECT: Final[str] = "daily:mode:select"  # Guided mode (select from sprint)
    DAILY_MODE_TEXT: Final[str] = "daily:mode:text"  # Free text mode (legacy)
    DAILY_MODE_TABS: Final[str] = "daily:mode:tabs"  # Tab-based mode (new)
    
    # Guided daily flow (select tasks from sprint)
    DAILY_SELECT_YESTERDAY_PREFIX: Final[str] = "daily:sel:y:"  # daily:sel:y:issue_key
    DAILY_SELECT_TODAY_PREFIX: Final[str] = "daily:sel:t:"  # daily:sel:t:issue_key
    DAILY_UNSELECT_PREFIX: Final[str] = "daily:unsel:"  # daily:unsel:issue_key
    DAILY_STEP_YESTERDAY: Final[str] = "daily:step:yesterday"
    DAILY_STEP_TODAY: Final[str] = "daily:step:today"
    DAILY_STEP_BLOCKERS: Final[str] = "daily:step:blockers"
    DAILY_BLOCKERS_NONE: Final[str] = "daily:blockers:none"
    DAILY_BLOCKERS_HAVE: Final[str] = "daily:blockers:have"
    DAILY_GUIDED_CONFIRM: Final[str] = "daily:guided:confirm"
    DAILY_SEND_ANYWAY: Final[str] = "daily:send_anyway"  # Send daily even if reporting disabled
    DAILY_GUIDED_BACK: Final[str] = "daily:guided:back"
    DAILY_SEARCH: Final[str] = "daily:search"  # Search for task not in sprint
    
    # Tab-based daily actions
    DAILY_TAB_YESTERDAY: Final[str] = "daily:tab:yesterday"
    DAILY_TAB_TODAY: Final[str] = "daily:tab:today"
    DAILY_TAB_BLOCKERS: Final[str] = "daily:tab:blockers"
    DAILY_TAB_CONFIRM: Final[str] = "daily:tab:confirm"
    DAILY_TAB_SKIP_SECTION: Final[str] = "daily:tab:skip"  # Skip current section
    
    # Daily result actions
    DAILY_RESULT_DETAILS: Final[str] = "daily:result:details"
    DAILY_RESULT_FIX_PREFIX: Final[str] = "daily:result:fix:"  # Fix unmatched items
    
    # Team menu
    TEAM_MEMBERS: Final[str] = "menu:team:members"
    TEAM_STATS: Final[str] = "menu:team:stats"
    TEAM_REQUEST: Final[str] = "menu:team:request"
    TEAM_JIRA_SETTINGS: Final[str] = "menu:team:jira"
    TEAM_MEMBER_PREFIX: Final[str] = "menu:team:member:"  # View member details
    TEAM_RENAME: Final[str] = "menu:team:rename"  # Rename team
    
    # Poll settings (teamlead)
    POLL_SETTINGS: Final[str] = "menu:team:poll_settings"  # Poll settings menu
    POLL_WHO: Final[str] = "menu:team:poll:who"  # Who to poll
    POLL_SCHEDULE: Final[str] = "menu:team:poll:schedule"  # Schedule screen
    POLL_DAYS_PREFIX: Final[str] = "menu:team:poll:day:"  # Toggle day (0-6)
    POLL_DAYS_WEEKDAYS: Final[str] = "menu:team:poll:days:weekdays"  # Set Mon-Fri
    POLL_DAYS_ALL: Final[str] = "menu:team:poll:days:all"  # Set all days
    POLL_DAYS_CLEAR: Final[str] = "menu:team:poll:days:clear"  # Clear all days
    POLL_TOGGLE_MEMBER_PREFIX: Final[str] = "menu:team:poll:toggle:"  # Toggle member participation
    POLL_ENABLED_ON: Final[str] = "menu:team:poll:enabled:on"  # Enable polls
    POLL_ENABLED_OFF: Final[str] = "menu:team:poll:enabled:off"  # Disable polls
    
    # Sprint analytics
    SPRINT_INFO: Final[str] = "menu:sprint:info"
    SPRINT_TASKS: Final[str] = "menu:sprint:tasks"
    SPRINT_VELOCITY: Final[str] = "menu:sprint:velocity"
    
    # Jira integration
    JIRA_LINK: Final[str] = "menu:jira:link"
    JIRA_UNLINK: Final[str] = "menu:jira:unlink"
    JIRA_LINK_MEMBER_PREFIX: Final[str] = "menu:jira:link_member:"
    JIRA_SELECT_USER_PREFIX: Final[str] = "menu:jira:select_user:"
    JIRA_SETUP_URL: Final[str] = "menu:jira:setup:url"
    JIRA_SETUP_TOKEN: Final[str] = "menu:jira:setup:token"
    JIRA_SETUP_PROJECT_PREFIX: Final[str] = "menu:jira:setup:project:"
    JIRA_SETUP_BOARD_PREFIX: Final[str] = "menu:jira:setup:board:"
    JIRA_DISCONNECT: Final[str] = "menu:jira:disconnect"
    
    # Invite (dynamic parts will be appended)
    INVITE_SHOW_PREFIX: Final[str] = "menu:team:invite:show:"
    INVITE_NEW_PREFIX: Final[str] = "menu:team:invite:new:"
    INVITE_REVOKE_PREFIX: Final[str] = "menu:team:invite:revoke:"
    
    # Settings
    SETTINGS_TIME: Final[str] = "menu:settings:time"
    SETTINGS_TZ: Final[str] = "menu:settings:tz"
    SETTINGS_ON: Final[str] = "menu:settings:on"
    SETTINGS_OFF: Final[str] = "menu:settings:off"
    SETTINGS_JIRA: Final[str] = "menu:settings:jira"
    SETTINGS_DISPLAY_NAME: Final[str] = "menu:settings:display_name"
    
    # Display name onboarding
    DISPLAY_NAME_USE_TG: Final[str] = "menu:display_name:use_tg"  # Use Telegram name
    DISPLAY_NAME_USE_USERNAME: Final[str] = "menu:display_name:use_username"  # Use @username
    DISPLAY_NAME_ENTER: Final[str] = "menu:display_name:enter"  # Enter manually
    DISPLAY_NAME_SKIP: Final[str] = "menu:display_name:skip"  # Skip for now
    
    # Team actions
    LEAVE_TEAM: Final[str] = "menu:leave_team"
    LEAVE_TEAM_CONFIRM: Final[str] = "menu:leave_team:confirm"
    SWITCH_TEAM_CONFIRM_PREFIX: Final[str] = "menu:switch_team:"  # menu:switch_team:team_id:token
    SWITCH_TEAM_CANCEL: Final[str] = "menu:switch_team:cancel"
    
    # Member actions (by teamlead)
    MEMBER_SET_NAME_PREFIX: Final[str] = "menu:member:set_name:"
    MEMBER_SET_ROLE_PREFIX: Final[str] = "menu:member:set_role:"
    MEMBER_ROLE_SELECT_PREFIX: Final[str] = "menu:member:role:"  # menu:member:role:user_id:role
    
    # Jira task matching confirmation
    JIRA_CONFIRM_MATCH_PREFIX: Final[str] = "menu:jira:confirm:"  # menu:jira:confirm:task_idx:issue_key
    JIRA_REJECT_MATCH_PREFIX: Final[str] = "menu:jira:reject:"  # menu:jira:reject:task_idx
    JIRA_SELECT_TASK_PREFIX: Final[str] = "menu:jira:select:"  # menu:jira:select:task_idx:issue_key
    
    # Daily report actions (new enhanced flow)
    DAILY_CREATE_BACKLOG_PREFIX: Final[str] = "daily:create:"  # daily:create:item_idx
    DAILY_ADD_SPRINT_PREFIX: Final[str] = "daily:sprint:"  # daily:sprint:issue_key
    DAILY_CLOSE_ISSUE_PREFIX: Final[str] = "daily:close:"  # daily:close:issue_key
    DAILY_IGNORE_PREFIX: Final[str] = "daily:ignore:"  # daily:ignore:item_idx
    DAILY_FIND_SIMILAR_PREFIX: Final[str] = "daily:find:"  # daily:find:item_idx
    DAILY_REASSIGN_PREFIX: Final[str] = "daily:reassign:"  # daily:reassign:issue_key
    
    # Digest/Analytics actions
    DIGEST_TEAM: Final[str] = "menu:digest:team"
    DIGEST_PERSONAL: Final[str] = "menu:digest:personal"
    DIGEST_RISKS: Final[str] = "menu:digest:risks"
    DIGEST_BLOCKERS: Final[str] = "menu:digest:blockers"
    DIGEST_OVERDUE: Final[str] = "menu:digest:overdue"
    
    # Reminder actions
    REMINDER_SEND_ALL_PREFIX: Final[str] = "reminder:send_all:"
    REMINDER_SHOW_REPORTED_PREFIX: Final[str] = "reminder:show_reported:"
    
    # Blocker actions (from escalation)
    BLOCKER_TAKE_PREFIX: Final[str] = "blocker:take:"
    BLOCKER_VIEW_PREFIX: Final[str] = "blocker:view:"
    BLOCKER_DISMISS_PREFIX: Final[str] = "blocker:dismiss:"
    
    # PO Digest actions
    PO_DIGEST: Final[str] = "menu:po:digest"
    PO_EPICS: Final[str] = "menu:po:epics"
    PO_EPIC_PREFIX: Final[str] = "po:epic:"  # po:epic:EPIC-123
    PO_FORECAST: Final[str] = "menu:po:forecast"
    PO_RISKS: Final[str] = "menu:po:risks"
    
    DIGEST_MEMBERS: Final[str] = "menu:digest:members"  # List of team members
    DIGEST_MEMBER_PREFIX: Final[str] = "menu:digest:member:"  # Member card: menu:digest:member:user_id
    DIGEST_REMIND_PREFIX: Final[str] = "menu:digest:remind:"  # Remind member: menu:digest:remind:user_id
    DIGEST_REMIND_ALL: Final[str] = "menu:digest:remind:all"  # Remind all overdue
    DIGEST_BLOCKER_PREFIX: Final[str] = "menu:digest:blocker:"  # Blocker card: menu:digest:blocker:idx
    DIGEST_BLOCKERS_PAGE_PREFIX: Final[str] = "menu:digest:blockers:page:"  # Pagination
    
    # Blocker escalation actions
    ESCALATE_BLOCKER_PREFIX: Final[str] = "escalate:blocker:"  # escalate:blocker:idx
    ESCALATE_TO_LEAD: Final[str] = "escalate:to:lead"  # Send to teamlead
    ESCALATE_TO_PRODUCT: Final[str] = "escalate:to:product"  # Send to product owner
    ESCALATE_CREATE_JIRA: Final[str] = "escalate:create:jira"  # Create Jira blocker task
    ESCALATE_COMMENT_JIRA: Final[str] = "escalate:comment:jira"  # Add comment to related task
    ESCALATE_NOTIFY_ONLY: Final[str] = "escalate:notify:only"  # Just notify, no action
    
    # Settings pagination (dynamic parts will be appended)
    SETTINGS_TIME_PAGE_PREFIX: Final[str] = "menu:settings:time:page:"
    SETTINGS_SET_TIME_PREFIX: Final[str] = "menu:settings:set_time:"
    SETTINGS_TZ_PAGE_PREFIX: Final[str] = "menu:settings:tz:page:"
    SETTINGS_SET_TZ_PREFIX: Final[str] = "menu:settings:set_tz:"


# ============================================================================
# Reply Keyboard Buttons (bottom persistent menu)
# ============================================================================
class ReplyButton:
    MENU: Final[str] = "🏠 Меню"
    DAILY: Final[str] = "📝 Daily"
    HELP: Final[str] = "❓ Связь и правила"


# ============================================================================
# Time slots (30-min intervals)
# ============================================================================
TIME_SLOTS: Final[list[str]] = [f"{h:02d}:{m:02d}" for h in range(24) for m in (0, 30)]

# ============================================================================
# Popular timezones (encoded to avoid "/" in callback_data)
# Key: short code for callback_data, Value: IANA timezone name
# ============================================================================
TIMEZONE_MAP: Final[dict[str, str]] = {
    "utc": "UTC",
    "msk": "Europe/Moscow",
    "lon": "Europe/London",
    "ber": "Europe/Berlin",
    "par": "Europe/Paris",
    "min": "Europe/Minsk",
    "alm": "Asia/Almaty",
    "nsb": "Asia/Novosibirsk",
    "yer": "Asia/Yerevan",
    "tbs": "Asia/Tbilisi",
    "dub": "Asia/Dubai",
    "tas": "Asia/Tashkent",
    "bis": "Asia/Bishkek",
    "tok": "Asia/Tokyo",
    "sha": "Asia/Shanghai",
    "nyc": "America/New_York",
    "chi": "America/Chicago",
    "lax": "America/Los_Angeles",
    "tor": "America/Toronto",
    "sao": "America/Sao_Paulo",
}

# Reverse map for decoding
TIMEZONE_CODE_TO_NAME: Final[dict[str, str]] = TIMEZONE_MAP
TIMEZONE_NAME_TO_CODE: Final[dict[str, str]] = {v: k for k, v in TIMEZONE_MAP.items()}

# Ordered list for display
TIMEZONE_LIST: Final[list[tuple[str, str]]] = list(TIMEZONE_MAP.items())


# ============================================================================
# Human-readable role names
# ============================================================================
ROLE_DISPLAY = {
    "teamlead": "Тимлид",
    "dev": "Разработчик",
    "qa": "Тестировщик",
    "pm": "Product Owner",
}


def get_role_display(role: str) -> str:
    """Get human-readable role name."""
    return ROLE_DISPLAY.get(role, role)


# ============================================================================
# Month names in Russian
# ============================================================================
MONTH_NAMES_RU: Final[list[str]] = [
    "янв", "фев", "мар", "апр", "май", "июн",
    "июл", "авг", "сен", "окт", "ноя", "дек"
]


__all__ = [
    "UIState",
    "Action",
    "ReplyButton",
    "TIME_SLOTS",
    "TIMEZONE_MAP",
    "TIMEZONE_CODE_TO_NAME",
    "TIMEZONE_NAME_TO_CODE",
    "TIMEZONE_LIST",
    "ROLE_NAMES",
    "get_role_display",
    "MONTH_NAMES_RU",
]
