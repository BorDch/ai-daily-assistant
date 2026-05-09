"""UI Screen builders for Telegram bot.

Each function returns a payload dict with:
- chat_id: int
- text: str  
- reply_markup: dict (inline_keyboard or keyboard)
- message_id: Optional[int] - if set, message will be edited instead of sent

Convention:
- Functions prefixed with `screen_` return full payloads for rendering
- Functions prefixed with `markup_` return only reply_markup dicts
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo


def escape_markdown(text: str) -> str:
    """Escape Markdown special characters in user-provided text.
    
    For Telegram Markdown mode, only escape: _ * ` [
    """
    if not text:
        return text
    # Escape only the essential Markdown characters for Telegram
    result = str(text)
    for char in ['\\', '_', '*', '`', '[']:
        result = result.replace(char, '\\' + char)
    return result

from src.integrations.telegram.constants import (
    Action,
    MONTH_NAMES_RU,
    ReplyButton,
    TIME_SLOTS,
    TIMEZONE_LIST,
    TIMEZONE_NAME_TO_CODE,
    get_role_display,
)


# ============================================================================
# Reply Keyboard (persistent bottom menu)
# ============================================================================
def get_reply_keyboard() -> dict:
    """Returns the persistent bottom menu keyboard."""
    return {
        "keyboard": [[ReplyButton.MENU, ReplyButton.DAILY, ReplyButton.HELP]],
        "resize_keyboard": True,
    }


# ============================================================================
# Inline Keyboard Builders
# ============================================================================
def markup_main_menu(is_teamlead: bool = False, role: str = "dev", display_name_missing: bool = False) -> dict:
    """Build inline keyboard for main menu based on role."""
    kb = []
    # Display name warning button if not set
    if display_name_missing:
        kb.append([{"text": "✏️ Установить отображаемое имя", "callback_data": Action.SETTINGS_DISPLAY_NAME}])
    kb.append([{"text": "📝 Заполнить daily", "callback_data": Action.DAILY}])
    # Team menu only for teamleads
    if is_teamlead:
        kb.append([{"text": "👥 Команда", "callback_data": Action.TEAM}])
    # Settings available to all
    kb.append([{"text": "⚙️ Мои настройки", "callback_data": Action.SETTINGS}])
    # Analytics only for teamleads
    if is_teamlead:
        kb.append([{"text": "📈 Аналитика", "callback_data": Action.ANALYTICS}])
    return {"inline_keyboard": kb}


def markup_team_menu(jira_connected: bool = False, is_teamlead: bool = False) -> dict:
    """Build inline keyboard for team management menu.
    
    Args:
        jira_connected: Whether Jira is connected for this team
        is_teamlead: Whether the user is a teamlead (shows more options)
    """
    kb = []
    
    if is_teamlead:
        # Teamlead sees full menu with team management
        kb.append([
            {"text": "👥 Состав команды", "callback_data": Action.TEAM_MEMBERS},
            {"text": "📊 Статистика", "callback_data": Action.TEAM_STATS},
        ])
        kb.append([{"text": "🔗 Инвайт-ссылка", "callback_data": f"{Action.INVITE_SHOW_PREFIX}dev"}])
        kb.append([{"text": "📨 Запросить отчёты", "callback_data": Action.TEAM_REQUEST}])
        kb.append([{"text": "📅 Расписание опросов", "callback_data": Action.POLL_SETTINGS}])
        kb.append([{"text": "✏️ Переименовать команду", "callback_data": Action.TEAM_RENAME}])
        # Jira settings button
        jira_status = "✅" if jira_connected else "⚙️"
        kb.append([{"text": f"{jira_status} Настройки Jira", "callback_data": Action.TEAM_JIRA_SETTINGS}])
    else:
        # Regular member sees limited menu
        kb.append([{"text": "📊 Статистика", "callback_data": Action.TEAM_STATS}])
    
    kb.append([{"text": "⬅️ Назад", "callback_data": Action.ROOT}])
    return {"inline_keyboard": kb}


def markup_settings(jira_linked: bool = False, jira_available: bool = False, is_teamlead: bool = False) -> dict:
    """Build inline keyboard for settings menu.
    
    Note: Time/timezone settings moved to 'Расписание опросов' in team menu.
    Personal settings now only contain participation toggle, display name, and Jira link.
    """
    kb = []
    kb.append([
        {"text": "✅ Участвовать", "callback_data": Action.SETTINGS_ON},
        {"text": "🚫 Не участвовать", "callback_data": Action.SETTINGS_OFF},
    ])
    # Display name setting
    kb.append([{"text": "✏️ Изменить имя", "callback_data": Action.SETTINGS_DISPLAY_NAME}])
    # Jira link button (only if team has Jira configured)
    if jira_available:
        jira_status = "✅" if jira_linked else "🔗"
        kb.append([{"text": f"{jira_status} Привязать Jira", "callback_data": Action.SETTINGS_JIRA}])
    kb.append([{"text": "⬅️ Назад", "callback_data": Action.ROOT}])
    return {"inline_keyboard": kb}


def markup_time_picker(page: int = 0, page_size: int = 12) -> dict:
    """Build paginated time picker keyboard."""
    total_pages = (len(TIME_SLOTS) + page_size - 1) // page_size
    page = max(0, min(page, total_pages - 1))
    start = page * page_size
    subset = TIME_SLOTS[start : start + page_size]

    rows = []
    row = []
    for i, t in enumerate(subset, 1):
        row.append({"text": t, "callback_data": f"{Action.SETTINGS_SET_TIME_PREFIX}{t}"})
        if i % 3 == 0:
            rows.append(row)
            row = []
    if row:
        rows.append(row)

    # Navigation row
    nav = []
    if page > 0:
        nav.append({"text": "⬅️", "callback_data": f"{Action.SETTINGS_TIME_PAGE_PREFIX}{page - 1}"})
    nav.append({"text": f"Стр {page + 1}/{total_pages}", "callback_data": Action.NOOP})
    if page < total_pages - 1:
        nav.append({"text": "➡️", "callback_data": f"{Action.SETTINGS_TIME_PAGE_PREFIX}{page + 1}"})
    rows.append(nav)
    rows.append([{"text": "⬅️ Назад", "callback_data": Action.SETTINGS}])

    return {"inline_keyboard": rows}


def markup_timezone_picker(page: int = 0, page_size: int = 8) -> dict:
    """Build paginated timezone picker keyboard with encoded tz codes."""
    total_pages = (len(TIMEZONE_LIST) + page_size - 1) // page_size
    page = max(0, min(page, total_pages - 1))
    start = page * page_size
    subset = TIMEZONE_LIST[start : start + page_size]

    rows = []
    for code, name in subset:
        # Display full name, but use short code in callback_data
        rows.append([{"text": name, "callback_data": f"{Action.SETTINGS_SET_TZ_PREFIX}{code}"}])

    # Navigation row
    nav = []
    if page > 0:
        nav.append({"text": "⬅️", "callback_data": f"{Action.SETTINGS_TZ_PAGE_PREFIX}{page - 1}"})
    nav.append({"text": f"Стр {page + 1}/{total_pages}", "callback_data": Action.NOOP})
    if page < total_pages - 1:
        nav.append({"text": "➡️", "callback_data": f"{Action.SETTINGS_TZ_PAGE_PREFIX}{page + 1}"})
    rows.append(nav)
    rows.append([{"text": "⬅️ Назад", "callback_data": Action.SETTINGS}])

    return {"inline_keyboard": rows}


def markup_invite(role: str) -> dict:
    """Build inline keyboard for invite screen."""
    return {
        "inline_keyboard": [
            [
                {"text": "🔁 Ссылка для QA", "callback_data": f"{Action.INVITE_SHOW_PREFIX}qa"},
                {"text": "🔁 Ссылка для Dev", "callback_data": f"{Action.INVITE_SHOW_PREFIX}dev"},
            ],
            [{"text": "⬅️ Назад", "callback_data": Action.TEAM}],
        ]
    }


def markup_daily_preview() -> dict:
    """Build inline keyboard for daily report preview."""
    return {
        "inline_keyboard": [
            [{"text": "✅ Подтвердить отправку", "callback_data": Action.CONFIRM}],
            [{"text": "✏️ Отредактировать", "callback_data": Action.EDIT}],
        ]
    }


# ============================================================================
# Screen Payload Builders
# ============================================================================
def screen_start(chat_id: int) -> dict:
    """Build start screen payload with reply keyboard."""
    return {
        "chat_id": chat_id,
        "text": "👋 Привет! Я помогу собрать daily-отчёты. Используйте кнопки снизу или меню в чате.",
        "reply_markup": get_reply_keyboard(),
    }


def screen_main_menu(
    chat_id: int,
    team_name: str,
    role: str,
    status: str,
    participates: bool,
    daily_time: str,
    timezone_str: str,
    is_teamlead: bool,
    jira_connected: bool = False,
    jira_linked: bool = False,
    display_name_missing: bool = False,
    message_id: Optional[int] = None,
) -> dict:
    """Build main menu screen payload."""
    participation = "да" if participates else "нет"
    role_display = get_role_display(role)
    
    # Jira status: show both team connection and personal link
    if jira_connected:
        if jira_linked:
            jira_status = "✅ подключена, аккаунт привязан"
        else:
            jira_status = "✅ подключена, аккаунт не привязан"
    else:
        jira_status = "❌ не подключена"
    
    # Warning if display name not set - prominent banner per task.md
    warning = ""
    if display_name_missing:
        warning = (
            "⚠️ *Укажите отображаемое имя для дайджестов*\n"
            "Без имени вы будете видны как ID в отчётах команды.\n\n"
        )
    
    text = (
        f"{warning}"
        f"👥 Команда: {team_name}\n"
        f"🎭 Роль: {role_display}\n"
        f"📊 Опросы: {participation}\n"
        f"⏰ Время опроса: {daily_time}\n"
        f"🌍 Таймзона: {timezone_str}\n"
        f"📌 Jira: {jira_status}\n\n"
        "Выберите действие:"
    )
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": markup_main_menu(is_teamlead, role, display_name_missing),
    }
    # Add parse_mode if warning contains markdown
    if display_name_missing:
        payload["parse_mode"] = "Markdown"
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_status(
    chat_id: int,
    user_id: str,
    team_name: str,
    role: str,
    status: str,
    participates: bool,
    daily_time: str,
    timezone_str: str,
    last_report_at: Optional[str],
    is_teamlead: bool,
    display_name: Optional[str] = None,
    message_id: Optional[int] = None,
) -> dict:
    """Build personal status screen with detailed info."""
    participation = "да" if participates else "нет"
    role_display = get_role_display(role)
    
    # Format last report time
    if last_report_at:
        try:
            from datetime import datetime, timezone as tz
            dt = datetime.fromisoformat(last_report_at)
            last_report_str = dt.strftime("%d.%m.%Y %H:%M")
        except:
            last_report_str = last_report_at
    else:
        last_report_str = "никогда"
    
    lines = ["📊 Мой статус\n"]
    if display_name:
        lines.append(f"👤 Имя: {display_name}")
    lines.extend([
        f"🆔 ID: {user_id}",
        f"👥 Команда: {team_name}",
        f"🎭 Роль: {role_display}",
        f"📌 Статус: {status}",
        f"📋 Участие в опросах: {participation}",
        f"⏰ Время опроса: {daily_time}",
        f"🌍 Таймзона: {timezone_str}",
        f"📝 Последний отчёт: {last_report_str}",
    ])
    
    kb = [[{"text": "⬅️ Назад в меню", "callback_data": Action.ROOT}]]
    
    payload = {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_main_menu_no_team(chat_id: int, message_id: Optional[int] = None) -> dict:
    """Build main menu screen for user without team."""
    text = (
        "👋 Вы не состоите ни в одной команде.\n\n"
        "Выберите действие:"
    )
    kb = [
        [{"text": "➕ Создать команду (я тимлид)", "callback_data": Action.CREATE_TEAM}],
        [{"text": "🔗 Войти по инвайт-ссылке", "callback_data": Action.JOIN_INVITE_INFO}],
        [{"text": "ℹ️ Как это работает", "callback_data": Action.HOW_IT_WORKS}],
    ]
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_join_invite_info(chat_id: int, message_id: Optional[int] = None) -> dict:
    """Build screen explaining how to join via invite."""
    text = (
        "🔗 **Как войти по инвайт-ссылке**\n\n"
        "1. Попросите тимлида прислать вам ссылку\n"
        "2. Перейдите по ссылке — бот подключит вас автоматически\n\n"
        "Ссылка выглядит так:\n"
        "`t.me/BotName?start=invite_...`"
    )
    kb = [[{"text": "⬅️ Назад", "callback_data": Action.ROOT}]]
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_how_it_works(chat_id: int, message_id: Optional[int] = None) -> dict:
    """Build 'how it works' info screen."""
    text = (
        "ℹ️ **Как это работает**\n\n"
        "📋 **Daily-отчёты** — короткие ежедневные отчёты:\n"
        "• Что сделано вчера\n"
        "• Что планируется сегодня\n"
        "• Есть ли блокеры\n\n"
        "👥 **Команда** — тимлид создаёт команду и приглашает участников по ссылке\n\n"
        "📊 **Jira** — можно подключить Jira для автоматической привязки задач\n\n"
        "⏰ **Опросы** — бот напоминает заполнить daily в выбранное время"
    )
    kb = [[{"text": "⬅️ Назад", "callback_data": Action.ROOT}]]
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_create_team_success(
    chat_id: int,
    team_name: str,
    member_count: int = 1,
    jira_connected: bool = False,
    message_id: Optional[int] = None,
) -> dict:
    """Build teamlead menu after team creation (per task.md section B)."""
    jira_status = "✅ подключена" if jira_connected else "❌ не подключена"
    text = (
        f"✅ Команда создана!\n\n"
        f"👥 Команда: {team_name}\n"
        f"👤 Участников: {member_count}\n"
        f"📌 Jira: {jira_status}\n"
        f"⏰ Опросы: ❌ не настроены\n\n"
        f"Что дальше:"
    )
    kb = [
        [{"text": "🔗 Инвайт-ссылка", "callback_data": f"{Action.INVITE_SHOW_PREFIX}dev"}],
        [{"text": "⚙️ Настроить Jira", "callback_data": Action.TEAM_JIRA_SETTINGS}],
        [{"text": "⏰ Настройки опроса", "callback_data": Action.SETTINGS}],
        [{"text": "👥 Состав команды", "callback_data": Action.TEAM_MEMBERS}],
        [{"text": "🧾 Дайджест", "callback_data": Action.DIGEST_TEAM}],
    ]
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_onboard_name(
    chat_id: int,
    tg_name: Optional[str] = None,
    tg_username: Optional[str] = None,
    message_id: Optional[int] = None,
) -> dict:
    """Onboarding step 1: Choose display name (after invite join)."""
    text = "👋 **Добро пожаловать в команду!**\n\nКак отображать вас в команде?"
    
    kb = []
    if tg_name:
        kb.append([{"text": f"✅ Имя Telegram ({tg_name})", "callback_data": Action.ONBOARD_NAME_TG}])
    if tg_username:
        kb.append([{"text": f"✅ @{tg_username}", "callback_data": Action.ONBOARD_NAME_USERNAME}])
    kb.append([{"text": "✏️ Ввести вручную", "callback_data": Action.ONBOARD_NAME_ENTER}])
    kb.append([{"text": "⏭ Пропустить", "callback_data": Action.ONBOARD_NAME_SKIP}])
    
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_onboard_participate(chat_id: int, message_id: Optional[int] = None) -> dict:
    """Onboarding step 2: Choose participation in daily surveys."""
    text = "📊 **Участие в опросах**\n\nПолучать daily-опросы от бота?"
    kb = [
        [{"text": "✅ Участвовать", "callback_data": Action.ONBOARD_PARTICIPATE_YES}],
        [{"text": "❌ Не участвовать", "callback_data": Action.ONBOARD_PARTICIPATE_NO}],
    ]
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_onboard_complete(chat_id: int, message_id: Optional[int] = None) -> dict:
    """Onboarding complete - show success and go to main menu."""
    text = "✅ **Настройка завершена!**\n\nТеперь вы можете заполнять daily-отчёты."
    kb = [[{"text": "🏠 Перейти в меню", "callback_data": Action.ROOT}]]
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_team_menu(
    chat_id: int,
    is_teamlead: bool = False,
    jira_connected: bool = False,
    message_id: Optional[int] = None,
) -> dict:
    """Build team menu screen payload."""
    payload = {
        "chat_id": chat_id,
        "text": "Меню команды:",
        "reply_markup": markup_team_menu(jira_connected=jira_connected, is_teamlead=is_teamlead),
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_analytics_menu(
    chat_id: int,
    is_teamlead: bool,
    jira_connected: bool = False,
    message_id: Optional[int] = None,
) -> dict:
    """Analytics/digest menu screen."""
    text = "📊 Аналитика и дайджесты\n\nВыберите что посмотреть:"
    
    kb = []
    if is_teamlead:
        kb.append([{"text": "📋 Дайджест команды", "callback_data": Action.DIGEST_TEAM}])
    kb.append([{"text": "📝 Мой дайджест", "callback_data": Action.DIGEST_PERSONAL}])
    
    # PO Digest (Epic-based) - only if Jira connected
    if jira_connected:
        kb.append([{"text": "📌 PO-дайджест", "callback_data": Action.PO_DIGEST}])
        kb.append([{"text": "🏃 Спринт", "callback_data": Action.SPRINT_INFO}])
    
    # Teamlead-only buttons: risks, blockers, overdue
    if is_teamlead:
        kb.append([
            {"text": "⚠️ Риски", "callback_data": Action.DIGEST_RISKS},
            {"text": "🚧 Блокеры", "callback_data": Action.DIGEST_BLOCKERS},
        ])
        kb.append([{"text": "⏰ Кто не отчитался", "callback_data": Action.DIGEST_OVERDUE}])
    kb.append([{"text": "⬅️ Назад", "callback_data": Action.ROOT}])
    
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_settings(
    chat_id: int,
    daily_time: str,
    timezone_str: str,
    participates: bool,
    jira_available: bool = False,
    jira_linked: bool = False,
    jira_email: Optional[str] = None,
    is_teamlead: bool = False,
    display_name: Optional[str] = None,
    message_id: Optional[int] = None,
) -> dict:
    """Build settings screen payload.
    
    Note: Time/timezone info shown for reference only.
    To change time/tz, teamleads should use 'Расписание опросов' in team menu.
    """
    participation = "да" if participates else "нет"
    
    lines = ["⚙️ Мои настройки\n"]
    if display_name:
        lines.append(f"👤 Отображаемое имя: {display_name}")
    lines.extend([
        f"⏰ Время опроса: {daily_time}",
        f"🌍 Таймзона: {timezone_str}",
        f"📊 Получаете опросы: {participation}",
    ])
    
    if jira_available:
        if jira_linked and jira_email:
            lines.append(f"📌 Jira: ✅ {jira_email}")
        elif jira_linked:
            lines.append("📌 Jira: ✅ привязан")
        else:
            lines.append("📌 Jira: ❌ не привязан")
            lines.append("")
            lines.append("💡 Подключите Jira, чтобы:")
            lines.append("• Видеть свои задачи из спринта")
            lines.append("• Быстро выбирать задачи для daily")
            lines.append("• Автоматически обновлять статусы")
            lines.append("• Отслеживать прогресс по задачам")
    
    text = "\n".join(lines)
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": markup_settings(jira_linked=jira_linked, jira_available=jira_available, is_teamlead=is_teamlead),
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_daily_disabled(chat_id: int, message_id: Optional[int] = None) -> dict:
    """Build screen when daily reporting is disabled for user."""
    text = (
        "⚠️ **Daily-отчёты отключены**\n\n"
        "Вы отключили получение daily-опросов в настройках.\n\n"
        "Вы можете:\n"
        "• Включить опросы в ⚙️ Настройки\n"
        "• Отправить отчёт вручную сейчас"
    )
    
    kb = [
        [{"text": "✅ Отправить отчёт", "callback_data": Action.DAILY_SEND_ANYWAY}],
        [{"text": "⚙️ Настройки", "callback_data": Action.SETTINGS}],
        [{"text": "⬅️ В меню", "callback_data": Action.ROOT}],
    ]
    
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "Markdown",
        "reply_markup": {"inline_keyboard": kb},
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_time_picker(chat_id: int, page: int = 0, message_id: Optional[int] = None) -> dict:
    """Build time picker screen payload."""
    payload = {
        "chat_id": chat_id,
        "text": "Выберите время опроса:",
        "reply_markup": markup_time_picker(page),
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_timezone_picker(chat_id: int, page: int = 0, message_id: Optional[int] = None) -> dict:
    """Build timezone picker screen payload."""
    payload = {
        "chat_id": chat_id,
        "text": "Выберите таймзону:",
        "reply_markup": markup_timezone_picker(page),
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_team_members(
    chat_id: int,
    members: list,
    jira_connected: bool = False,
    message_id: Optional[int] = None,
) -> dict:
    """Build team members list screen payload with Jira status."""
    lines = ["👥 Состав команды:\n"]
    
    kb = []
    for m in members:
        daily_flag = "✅" if m.should_report else "❌"
        jira_flag = ""
        if jira_connected:
            jira_flag = " | 🔗" if getattr(m, 'jira_account_id', None) else " | ❌Jira"
        
        # Use consistent display name: custom > jira > user_id
        name_display = m.get_display_name() if hasattr(m, 'get_display_name') else (
            getattr(m, 'display_name', None) or getattr(m, 'jira_display_name', None) or m.user_id
        )
        
        lines.append(f"• {name_display} — {get_role_display(m.role)}{jira_flag}")
        lines.append(f"  └ daily: {daily_flag}")
        
        # Add button to view member details
        kb.append([{
            "text": f"👤 {name_display[:20]}",
            "callback_data": f"{Action.TEAM_MEMBER_PREFIX}{m.user_id}"
        }])
    
    kb.append([{"text": "⬅️ Назад", "callback_data": Action.TEAM}])
    
    payload = {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_member_details(
    chat_id: int,
    member,
    jira_connected: bool = False,
    message_id: Optional[int] = None,
) -> dict:
    """Build member details screen for teamlead."""
    # Use consistent display name
    name_display = member.get_display_name() if hasattr(member, 'get_display_name') else (
        getattr(member, 'display_name', None) or getattr(member, 'jira_display_name', None) or member.user_id
    )
    jira_name = getattr(member, 'jira_display_name', None)
    jira_account_id = getattr(member, 'jira_account_id', None)
    custom_name = getattr(member, 'display_name', None)
    
    lines = [
        f"👤 Участник: {name_display}\n",
        f"🆔 ID: {member.user_id}",
        f"🎭 Роль: {get_role_display(member.role)}",
        f"📌 Статус: {member.status}",
        f"📊 Участие в опросах: {'да' if member.should_report else 'нет'}",
    ]
    
    if custom_name:
        lines.append(f"✏️ Имя: {custom_name}")
    
    if member.last_report_at:
        lines.append(f"📝 Последний отчёт: {member.last_report_at[:10]}")
    
    if jira_connected:
        if jira_account_id:
            lines.append(f"\n🔗 Jira: ✅ {jira_name or 'привязан'}")
        else:
            lines.append("\n🔗 Jira: ❌ не привязан")
    
    kb = []
    # Button to set display name
    kb.append([{"text": "✏️ Изменить имя", "callback_data": f"{Action.MEMBER_SET_NAME_PREFIX}{member.user_id}"}])
    # Button to change role (not for teamlead members - they can't be demoted this way)
    if member.role != "teamlead":
        kb.append([{"text": "🎭 Изменить роль", "callback_data": f"{Action.MEMBER_SET_ROLE_PREFIX}{member.user_id}"}])
    if jira_connected:
        if jira_account_id:
            kb.append([{"text": "🔄 Изменить Jira", "callback_data": f"{Action.JIRA_LINK_MEMBER_PREFIX}{member.user_id}"}])
        else:
            kb.append([{"text": "🔗 Привязать Jira", "callback_data": f"{Action.JIRA_LINK_MEMBER_PREFIX}{member.user_id}"}])
    
    kb.append([{"text": "⬅️ Назад к команде", "callback_data": Action.TEAM_MEMBERS}])
    
    payload = {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_team_stats(
    chat_id: int,
    team_name: str,
    timezone_str: str,
    daily_time: str,
    members: list,
    is_teamlead: bool = False,
    jira_connected: bool = False,
    message_id: Optional[int] = None,
) -> dict:
    """Build team statistics screen payload."""
    lines = [
        f"📊 Статистика команды\n",
        f"👥 Команда: {team_name}",
        f"🌍 Часовой пояс: {timezone_str}",
        f"⏰ Время опроса: {daily_time}",
        "",
        "Участники:",
    ]
    for m in members:
        daily_flag = "✅" if m.should_report else "❌"
        # Use consistent display name
        name_display = m.get_display_name() if hasattr(m, 'get_display_name') else (
            getattr(m, 'display_name', None) or getattr(m, 'jira_display_name', None) or m.user_id
        )
        lines.append(f"• {name_display}: {get_role_display(m.role)}, daily: {daily_flag}")
    payload = {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": markup_team_menu(jira_connected=jira_connected, is_teamlead=is_teamlead),
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def format_invite_expires(dt_utc: datetime, tz_name: str) -> tuple[str, str]:
    """Format invite expiration date and remaining time."""
    try:
        tzinfo = ZoneInfo(tz_name)
        tz_display = tz_name
    except Exception:
        tzinfo = timezone.utc
        tz_display = "UTC"
    
    local_dt = dt_utc.astimezone(tzinfo)
    date_str = f"{local_dt.day} {MONTH_NAMES_RU[local_dt.month - 1]} {local_dt.year}, {local_dt.hour:02d}:{local_dt.minute:02d} ({tz_display})"
    
    delta = local_dt - datetime.now(tzinfo)
    if delta.total_seconds() <= 0:
        return date_str, "истекло"
    
    days = delta.days
    hours, rem = divmod(delta.seconds, 3600)
    minutes = rem // 60
    
    if days > 0:
        delta_str = f"{days}д {hours}ч"
    else:
        delta_str = f"{hours}ч {minutes}м"
    
    return date_str, delta_str


def screen_invite(
    chat_id: int,
    bot_username: str,
    team_id: str,
    team_name: str,
    invite_token: str,
    invite_role: str,
    message_id: Optional[int] = None,
) -> dict:
    """Build invite link screen payload."""
    role_human = get_role_display(invite_role)
    invite_url = f"https://t.me/{bot_username}?start=invite_{team_id}_{invite_token}"
    
    text = (
        f"🔗 Приглашение в команду «{team_name}»\n"
        "Человек по этой ссылке будет добавлен в команду и начнёт получать daily-опросы. "
        "Роль можно изменить позже.\n\n"
        f"Роль по умолчанию: {role_human}\n\n"
        "Ссылка (нажмите чтобы скопировать):\n"
        f"`{invite_url}`"
    )
    
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": markup_invite(invite_role),
        "parse_mode": "Markdown",
        "link_preview_options": {"is_disabled": True},
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_daily_prompt(chat_id: int, jira_connected: bool = False, jira_available: bool = False, message_id: Optional[int] = None) -> dict:
    """Build daily report prompt screen."""
    text = (
        "📝 **Daily Stand-up**\n\n"
        "Расскажите о своей работе:\n\n"
        "**Вчера:**\n"
        "Что вы сделали? Укажите задачи (например: AUTH-42, BACK-21)\n\n"
        "**Сегодня:**\n"
        "Что планируете делать?\n\n"
        "**Блокеры:**\n"
        "Есть ли проблемы, мешающие работе? Если нет — напишите \"нет\"\n\n"
        "💡 _Пример:_\n"
        "```\n"
        "Вчера: закончил AUTH-42, ревью BACK-15\n"
        "Сегодня: начну BACK-21\n"
        "Блокеры: нет\n"
        "```"
    )
    
    # Add Jira warning if available but not connected
    if jira_available and not jira_connected:
        text += (
            "\n\n⚠️ **Jira не подключен**\n"
            "Вы не видите свои задачи из спринта.\n"
            "Подключите Jira в ⚙️ Настройки для удобного выбора задач."
        )
    
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_daily_tabs(
    chat_id: int,
    active_tab: str,
    yesterday_text: str = "",
    today_text: str = "",
    blockers_text: str = "",
    message_id: Optional[int] = None,
) -> dict:
    """Build tab-based daily report screen per task.md.
    
    Args:
        active_tab: 'yesterday', 'today', or 'blockers'
        yesterday_text: Current text for yesterday section
        today_text: Current text for today section
        blockers_text: Current text for blockers section
    """
    from datetime import datetime
    now = datetime.now().strftime("%H:%M")
    
    # Tab buttons with checkmarks for filled sections
    tab_buttons = []
    
    yesterday_icon = "✅" if yesterday_text else "📋"
    today_icon = "✅" if today_text else "📅"
    blockers_icon = "✅" if blockers_text else "🚧"
    
    # Highlight active tab with ▶
    if active_tab == "yesterday":
        tab_buttons.append({"text": f"▶ {yesterday_icon} Вчера", "callback_data": Action.DAILY_TAB_YESTERDAY})
    else:
        tab_buttons.append({"text": f"{yesterday_icon} Вчера", "callback_data": Action.DAILY_TAB_YESTERDAY})
    
    if active_tab == "today":
        tab_buttons.append({"text": f"▶ {today_icon} Сегодня", "callback_data": Action.DAILY_TAB_TODAY})
    else:
        tab_buttons.append({"text": f"{today_icon} Сегодня", "callback_data": Action.DAILY_TAB_TODAY})
    
    if active_tab == "blockers":
        tab_buttons.append({"text": f"▶ {blockers_icon} Блокеры", "callback_data": Action.DAILY_TAB_BLOCKERS})
    else:
        tab_buttons.append({"text": f"{blockers_icon} Блокеры", "callback_data": Action.DAILY_TAB_BLOCKERS})
    
    # Build content based on active tab
    lines = [
        f"📝 *Daily отчёт*",
        f"_Обновлено: {now}_",
        "",
    ]
    
    if active_tab == "yesterday":
        lines.append("*📋 Вчера — что сделали:*")
        if yesterday_text:
            lines.append(escape_markdown(yesterday_text))
        else:
            lines.append("_Напишите, что вы сделали вчера._")
            lines.append("_Например: AUTH-42, ревью BACK-15_")
    elif active_tab == "today":
        lines.append("*📅 Сегодня — что планируете:*")
        if today_text:
            lines.append(escape_markdown(today_text))
        else:
            lines.append("_Напишите, что планируете делать сегодня._")
            lines.append("_Например: BACK-21, тестирование_")
    elif active_tab == "blockers":
        lines.append("*🚧 Блокеры — что мешает работе:*")
        if blockers_text:
            lines.append(escape_markdown(blockers_text))
        else:
            lines.append("_Есть ли проблемы?_")
            lines.append("_Если нет — напишите \"нет\"_")
    
    lines.append("")
    lines.append("_Переключайтесь между вкладками для заполнения._")
    
    # Action buttons
    kb = [tab_buttons]
    
    # Skip current section button
    kb.append([{"text": "⏭ Пропустить раздел", "callback_data": Action.DAILY_TAB_SKIP_SECTION}])
    
    # Confirm button if at least one section filled
    if yesterday_text or today_text or blockers_text:
        kb.append([{"text": "✅ Готово", "callback_data": Action.DAILY_TAB_CONFIRM}])
    
    kb.append([{"text": "❌ Отмена", "callback_data": Action.ROOT}])
    
    payload = {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_daily_preview(
    chat_id: int,
    parse_status: str,
    confidence: float,
    tasks_yesterday_count: int,
    tasks_today_count: int,
    blockers_count: int,
    tasks_preview: str,
    message_id: Optional[int] = None,
    llm_fallback: bool = False,
    fallback_reason: Optional[str] = None,
) -> dict:
    """Build daily report preview screen."""
    # Show LLM service status if fallback occurred
    llm_notice = ""
    if llm_fallback:
        if fallback_reason == "network_error":
            llm_notice = "⚠️ Сервис ИИ-анализа временно недоступен. Использован базовый парсер.\n\n"
        else:
            llm_notice = "ℹ️ Отчёт обработан базовым парсером.\n\n"
    
    text = (
        f"{llm_notice}"
        "📝 **Предпросмотр отчёта**\n\n"
        f"{tasks_preview}\n\n"
        "─────────────────\n"
        "Нажми «Подтвердить отправку» или «Отредактировать»."
    )
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": markup_daily_preview(),
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_team_digest(chat_id: int, digest_text: str, has_blockers: bool = False, has_overdue: bool = False, has_risks: bool = False) -> Dict:
    """Team digest screen with action buttons for teamlead (task.md format)."""
    kb = []
    
    # Row 1: По людям + Блокеры (if any)
    row1 = [{"text": "👥 По людям", "callback_data": Action.DIGEST_MEMBERS}]
    if has_blockers:
        row1.append({"text": "🚧 Блокеры", "callback_data": Action.DIGEST_BLOCKERS})
    kb.append(row1)
    
    # Row 2: Риски + Кто не отчитался (if any)
    row2 = []
    if has_risks:
        row2.append({"text": "⚠️ Риски", "callback_data": Action.DIGEST_RISKS})
    if has_overdue:
        row2.append({"text": "⏰ Не отчитались", "callback_data": Action.DIGEST_OVERDUE})
    if row2:
        kb.append(row2)
    
    # Row 3: Обновить
    kb.append([{"text": "🔄 Обновить", "callback_data": Action.DIGEST_TEAM}])
    kb.append([{"text": "⬅️ Назад", "callback_data": Action.ANALYTICS}])
    
    return {
        "chat_id": chat_id,
        "text": digest_text,
        "reply_markup": {"inline_keyboard": kb},
    }


def screen_personal_digest(chat_id: int, digest_text: str) -> Dict:
    """Personal digest screen."""
    kb = [
        [{"text": "🔄 Обновить", "callback_data": Action.DIGEST_PERSONAL}],
        [{"text": "⬅️ Назад", "callback_data": Action.ANALYTICS}],
    ]
    return {
        "chat_id": chat_id,
        "text": digest_text,
        "reply_markup": {"inline_keyboard": kb},
    }


def screen_risks(
    chat_id: int,
    risks: list = None,
    overdue_count: int = 0,
    overdue_critical: int = 0,
    deadline_soon: int = 0,
    no_report_count: int = 0,
    stuck_blockers: int = 0,
    status_mismatch: int = 0,
) -> Dict:
    """Top risks screen with concrete data."""
    from datetime import datetime
    now = datetime.now().strftime("%H:%M:%S.%f")[:-3]  # Include milliseconds for unique content
    lines = ["⚠️ **Риски**", f"_Обновлено: {now}_\n"]
    
    has_risks = False
    
    if overdue_count > 0:
        has_risks = True
        critical_note = f" (из них {overdue_critical} просрочены >3 дней)" if overdue_critical > 0 else ""
        lines.append(f"🚨 Просроченные задачи: {overdue_count}{critical_note}")
    
    if deadline_soon > 0:
        has_risks = True
        lines.append(f"⏳ Дедлайн < 2 дней, прогресса нет: {deadline_soon} задач")
    
    if no_report_count > 0:
        has_risks = True
        word = "человек" if no_report_count == 1 else "человека" if no_report_count < 5 else "человек"
        lines.append(f"⏰ Нет отчёта >24 ч: {no_report_count} {word}")
    
    if stuck_blockers > 0:
        has_risks = True
        lines.append(f"🔁 Повторяющиеся блокеры >2 дней: {stuck_blockers} задач")
    
    if status_mismatch > 0:
        has_risks = True
        lines.append(f"⚡ Несогласованный статус (в отчёте «готово», в Jira не Done): {status_mismatch} задач")
    
    # Add custom risk strings if provided
    if risks:
        has_risks = True
        lines.append("")
        for r in risks:
            lines.append(f"• {r}")
    
    if not has_risks:
        lines = ["✅ Активных рисков не обнаружено!"]
    
    # Build drill-down buttons based on what risks exist
    kb = []
    
    # Row 1: Blockers and Overdue (most important)
    row1 = []
    if stuck_blockers > 0:
        row1.append({"text": f"🚧 Блокеры ({stuck_blockers})", "callback_data": Action.DIGEST_BLOCKERS})
    if no_report_count > 0:
        row1.append({"text": f"⏰ Не отчитались ({no_report_count})", "callback_data": Action.DIGEST_OVERDUE})
    if row1:
        kb.append(row1)
    
    # Row 2: Team digest for full context
    kb.append([{"text": "📋 К дайджесту команды", "callback_data": Action.DIGEST_TEAM}])
    
    # Row 3: Refresh and Back
    kb.append([{"text": "🔄 Обновить", "callback_data": Action.DIGEST_RISKS}])
    kb.append([{"text": "⬅️ Назад", "callback_data": Action.ANALYTICS}])
    return {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }


def screen_blockers(chat_id: int, blockers: list, page: int = 0) -> Dict:
    """All blockers screen with buttons for each blocker.
    
    blockers: [(user_id, display_name, description, severity)]
    page: pagination page (5 blockers per page)
    """
    from datetime import datetime
    now = datetime.now().strftime("%H:%M:%S.%f")[:-3]  # Include ms for unique content
    
    BLOCKERS_PER_PAGE = 5
    total = len(blockers)
    total_pages = max(1, (total + BLOCKERS_PER_PAGE - 1) // BLOCKERS_PER_PAGE)
    page = max(0, min(page, total_pages - 1))
    
    kb = []
    
    if blockers:
        # Count by severity
        critical = sum(1 for b in blockers if (b[3] if len(b) == 4 else b[2]) == "critical")
        high = sum(1 for b in blockers if (b[3] if len(b) == 4 else b[2]) == "high")
        medium = total - critical - high
        
        # Header with summary
        lines = [f"🚧 Блокеры команды ({total})"]
        
        # Severity breakdown
        severity_parts = []
        if critical > 0:
            severity_parts.append(f"🔴 {critical}")
        if high > 0:
            severity_parts.append(f"🟠 {high}")
        if medium > 0:
            severity_parts.append(f"🟡 {medium}")
        if severity_parts:
            lines.append(" | ".join(severity_parts))
        
        lines.append(f"_Обновлено: {now}_")
        lines.append("")
        lines.append("Выберите блокер:")
        text = "\n".join(lines)
        
        # Blocker buttons (paginated)
        start_idx = page * BLOCKERS_PER_PAGE
        end_idx = min(start_idx + BLOCKERS_PER_PAGE, total)
        
        for idx in range(start_idx, end_idx):
            item = blockers[idx]
            if len(item) == 4:
                user_id, display_name, desc, severity = item
            else:
                user_id, desc, severity = item
                display_name = user_id
            
            icon = "🔴" if severity == "critical" else "🟠" if severity == "high" else "🟡"
            # Truncate description for button (max ~25 chars)
            short_desc = desc[:22] + "..." if len(desc) > 25 else desc
            btn_text = f"{icon} {short_desc}"
            kb.append([{"text": btn_text, "callback_data": f"{Action.DIGEST_BLOCKER_PREFIX}{idx}"}])
        
        # Pagination buttons if needed
        if total_pages > 1:
            nav_row = []
            if page > 0:
                nav_row.append({"text": "⬅️", "callback_data": f"{Action.DIGEST_BLOCKERS_PAGE_PREFIX}{page-1}"})
            nav_row.append({"text": f"{page+1}/{total_pages}", "callback_data": "noop"})
            if page < total_pages - 1:
                nav_row.append({"text": "➡️", "callback_data": f"{Action.DIGEST_BLOCKERS_PAGE_PREFIX}{page+1}"})
            kb.append(nav_row)
    else:
        text = f"✅ Блокеров нет!\n_Обновлено: {now}_"
    
    kb.append([{"text": "🔄 Обновить", "callback_data": Action.DIGEST_BLOCKERS}])
    kb.append([{"text": "⬅️ Назад", "callback_data": Action.ANALYTICS}])
    
    return {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }


def screen_blocker_card(
    chat_id: int,
    blocker_idx: int,
    user_id: str,
    display_name: str,
    description: str,
    severity: str,
    jira_key: str = None,
    created_at: str = None,
) -> Dict:
    """Individual blocker card with details."""
    from datetime import datetime
    now = datetime.now().strftime("%H:%M")
    
    icon = "🔴" if severity == "critical" else "🟠" if severity == "high" else "🟡"
    severity_text = "Критичный" if severity == "critical" else "Высокий" if severity == "high" else "Средний"
    
    lines = [
        f"{icon} *Блокер #{blocker_idx + 1}*",
        f"_Обновлено: {now}_",
        "",
        f"*Критичность:* {severity_text}",
        f"*Владелец:* {escape_markdown(display_name or user_id)}",
        "",
        f"*Описание:*",
        escape_markdown(description),
    ]
    
    if jira_key:
        lines.append("")
        lines.append(f"*Задача:* `{jira_key}`")
    
    if created_at:
        lines.append(f"*Создан:* {created_at}")
    
    kb = [
        [{"text": "🚨 Эскалировать", "callback_data": f"{Action.ESCALATE_BLOCKER_PREFIX}{blocker_idx}"}],
        [{"text": "⬅️ К списку блокеров", "callback_data": Action.DIGEST_BLOCKERS}],
    ]
    
    return {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }


def screen_escalation_menu(
    chat_id: int,
    blocker_idx: int,
    user_id: str,
    display_name: str,
    description: str,
    severity: str,
    jira_key: str = None,
) -> Dict:
    """Escalation menu for blocker - choose target and action per task.md."""
    from datetime import datetime
    now = datetime.now().strftime("%H:%M")
    
    icon = "🔴" if severity == "critical" else "🟠" if severity == "high" else "🟡"
    severity_text = "Критичный" if severity == "critical" else "Высокий" if severity == "high" else "Средний"
    
    # Truncate description for display
    short_desc = description[:50] + "..." if len(description) > 50 else description
    
    lines = [
        f"🚨 *Эскалация блокера*",
        f"_Обновлено: {now}_",
        "",
        f"*Блокер:* {escape_markdown(short_desc)}",
        f"*Критичность:* {icon} {severity_text}",
        f"*Владелец:* {escape_markdown(display_name or user_id)}",
    ]
    
    if jira_key:
        lines.append(f"*Задача:* `{jira_key}`")
    
    lines.extend([
        "",
        "*Куда отправить:*",
    ])
    
    kb = []
    
    # Target selection
    kb.append([{"text": "🎯 Тимлиду в личку", "callback_data": Action.ESCALATE_TO_LEAD}])
    # Product owner option (if available in future)
    # kb.append([{"text": "🧑‍💼 Продакту", "callback_data": Action.ESCALATE_TO_PRODUCT}])
    
    lines.append("")
    lines.append("*Действие:*")
    
    # Action selection
    if jira_key:
        kb.append([{"text": "💬 Комментарий в задачу", "callback_data": Action.ESCALATE_COMMENT_JIRA}])
    kb.append([{"text": "📝 Создать Jira-таску (Blocker)", "callback_data": Action.ESCALATE_CREATE_JIRA}])
    kb.append([{"text": "✅ Просто уведомить", "callback_data": Action.ESCALATE_NOTIFY_ONLY}])
    
    kb.append([{"text": "⬅️ Назад к блокеру", "callback_data": f"{Action.DIGEST_BLOCKER_PREFIX}{blocker_idx}"}])
    
    return {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }


def screen_overdue(chat_id: int, overdue_members: list) -> Dict:
    """Overdue members screen. overdue_members: [(user_id, display_name, role, hours_since)]"""
    if overdue_members:
        lines = ["⏰ **Не отчитались (>24ч):**\n"]
        for item in overdue_members:
            if len(item) == 4:
                user_id, display_name, role, hours = item
                name = display_name or user_id
            else:
                user_id, role, hours = item
                name = user_id
            lines.append(f"• {name} ({role}) — {hours:.0f}ч назад")
        text = "\n".join(lines)
    else:
        text = "✅ Все участники отчитались вовремя!"
    
    kb = []
    if overdue_members:
        kb.append([{"text": "🔔 Напомнить всем", "callback_data": Action.DIGEST_REMIND_ALL}])
    kb.append([{"text": "🔄 Обновить", "callback_data": Action.DIGEST_OVERDUE}])
    kb.append([{"text": "⬅️ Назад", "callback_data": Action.DIGEST_TEAM}])
    
    return {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }


def screen_digest_members_list(chat_id: int, members: list) -> Dict:
    """Team members list for digest drill-down. members: [(user_id, display_name, health_icon, summary)]"""
    from datetime import datetime
    now = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    lines = ["👥 **Команда — выберите участника:**", f"_Обновлено: {now}_\n"]
    
    kb = []
    for user_id, display_name, health_icon, summary in members:
        name = display_name or user_id
        lines.append(f"{health_icon} {name} — {summary}")
        kb.append([{"text": f"{name}", "callback_data": f"{Action.DIGEST_MEMBER_PREFIX}{user_id}"}])
    
    kb.append([{"text": "⬅️ К дайджесту", "callback_data": Action.DIGEST_TEAM}])
    
    return {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }


def screen_digest_member_card(
    chat_id: int,
    user_id: str,
    display_name: str,
    tasks_yesterday: list,
    tasks_today: list,
    blockers: list,
    jira_stats: Optional[Dict] = None,
    is_overdue: bool = False,
) -> Dict:
    """Member card screen per task.md spec."""
    from datetime import datetime
    name = escape_markdown(display_name or user_id)
    status_icon = "🔴" if is_overdue else "🟢"
    now = datetime.now().strftime("%H:%M:%S.%f")[:-3]  # Include milliseconds for unique content
    lines = [f"👤 *{name}* {status_icon}", f"_Обновлено: {now}_\n"]
    
    # Yesterday tasks
    if tasks_yesterday:
        lines.append("*Вчера:*")
        for task in tasks_yesterday[:5]:
            lines.append(f"  • {escape_markdown(task)}")
    else:
        lines.append("*Вчера:* —")
    lines.append("")
    
    # Today tasks
    if tasks_today:
        lines.append("*Сегодня:*")
        for task in tasks_today[:5]:
            lines.append(f"  • {escape_markdown(task)}")
    else:
        lines.append("*Сегодня:* —")
    lines.append("")
    
    # Blockers
    if blockers:
        lines.append("*🚧 Блокеры:*")
        for desc, severity in blockers:
            icon = "🚨" if severity == "critical" else "⚠️"
            lines.append(f"  {icon} {escape_markdown(desc)}")
        lines.append("")
    
    # Jira stats if available
    if jira_stats:
        in_progress = jira_stats.get("in_progress", 0)
        overdue = jira_stats.get("overdue", 0)
        lines.append(f"*Jira:* {in_progress} In Progress" + (f", {overdue} Overdue" if overdue else ""))
    
    kb = []
    if is_overdue:
        kb.append([{"text": "🔔 Напомнить", "callback_data": f"{Action.DIGEST_REMIND_PREFIX}{user_id}"}])
    kb.append([{"text": "⬅️ К списку", "callback_data": Action.DIGEST_MEMBERS}])
    
    return {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }


def screen_help(chat_id: int, is_teamlead: bool = False) -> Dict:
    """Build help screen payload with reply keyboard and leave team option."""
    lines = [
        "ℹ️ Справка\n",
        f"{ReplyButton.MENU} — показать главное меню",
        f"{ReplyButton.DAILY} — отправить ежедневный отчёт",
        f"{ReplyButton.HELP} — эта справка\n",
        "Команды:",
        "/start — приветствие",
        "/my_status — мой статус",
        "/skip_today — пропустить опрос сегодня",
    ]
    
    if is_teamlead:
        lines.extend([
            "\nКоманды тимлида:",
            "/invite_link — ссылка для приглашения",
            "/set_time HH:MM — время опроса",
            "/set_timezone Europe/Moscow — таймзона",
        ])
    
    kb = [
        [{"text": "📋 Связь и правила", "callback_data": Action.HELP_RULES}],
        [{"text": "🚪 Выйти из команды", "callback_data": Action.LEAVE_TEAM}],
        [{"text": "⬅️ В меню", "callback_data": Action.ROOT}],
    ]
    
    return {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
    }


def screen_help_rules(chat_id: int) -> Dict:
    """Build help rules screen with role-specific instruction buttons."""
    text = (
        "📋 Связь и правила\n\n"
        "Выберите вашу роль для просмотра инструкций:"
    )
    
    kb = [
        [{"text": "👑 Тимлид", "callback_data": Action.HELP_ROLE_TEAMLEAD}],
        [{"text": "💻 Разработчик", "callback_data": Action.HELP_ROLE_DEV}],
        [{"text": "🧪 QA", "callback_data": Action.HELP_ROLE_QA}],
        [{"text": "⬅️ Назад", "callback_data": Action.HELP}],
    ]
    
    return {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
    }


def screen_help_role_teamlead(chat_id: int) -> Dict:
    """Build teamlead role instructions screen."""
    text = (
        "👑 Инструкция для Тимлида\n\n"
        "**Основные обязанности:**\n"
        "• Создание и управление командой\n"
        "• Настройка времени и расписания опросов\n"
        "• Приглашение участников через /invite_link\n"
        "• Просмотр аналитики команды\n"
        "• Контроль блокеров и рисков\n\n"
        "**Команды:**\n"
        "/invite_link — получить ссылку-приглашение\n"
        "/set_time HH:MM — установить время опроса\n"
        "/set_timezone Europe/Moscow — установить таймзону\n\n"
        "**Доступ:**\n"
        "• Раздел Аналитика (дайджесты, блокеры, риски)\n"
        "• Настройки команды и интеграций\n"
        "• Управление участниками\n\n"
        "📞 **Связь:** обратитесь к администратору проекта"
    )
    
    kb = [
        [{"text": "⬅️ Назад", "callback_data": Action.HELP_RULES}],
    ]
    
    return {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }


def screen_help_role_dev(chat_id: int) -> Dict:
    """Build developer role instructions screen."""
    text = (
        "💻 Инструкция для Разработчика\n\n"
        "**Основные обязанности:**\n"
        "• Ежедневная отправка daily-отчётов\n"
        "• Указание задач за вчера и на сегодня\n"
        "• Сообщение о блокерах и проблемах\n"
        "• Связь задач с Jira (если настроено)\n\n"
        "**Как отправить daily:**\n"
        "1. Нажмите 📝 Daily или /daily\n"
        "2. Напишите отчёт в свободной форме или выберите задачи из спринта\n"
        "3. Подтвердите отправку\n\n"
        "**Формат отчёта:**\n"
        "Вчера: закончил AUTH-42, ревью BACK-15\n"
        "Сегодня: начну FRONT-23\n"
        "Блокеры: нет\n\n"
        "**Команды:**\n"
        "/my_status — проверить свой статус\n"
        "/skip_today — пропустить опрос сегодня\n\n"
        "📞 **Связь:** обратитесь к тимлиду команды"
    )
    
    kb = [
        [{"text": "⬅️ Назад", "callback_data": Action.HELP_RULES}],
    ]
    
    return {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }


def screen_help_role_qa(chat_id: int) -> Dict:
    """Build QA role instructions screen."""
    text = (
        "🧪 Инструкция для QA\n\n"
        "**Основные обязанности:**\n"
        "• Ежедневная отправка daily-отчётов\n"
        "• Указание задач за вчера и на сегодня\n"
        "• Сообщение о найденных багах и блокерах\n"
        "• Связь задач с Jira (если настроено)\n\n"
        "**Как отправить daily:**\n"
        "1. Нажмите 📝 Daily или /daily\n"
        "2. Напишите отчёт в свободной форме или выберите задачи из спринта\n"
        "3. Подтвердите отправку\n\n"
        "**Формат отчёта:**\n"
        "Вчера: протестировал TEST-12, нашёл баг BUG-45\n"
        "Сегодня: буду тестировать TEST-13\n"
        "Блокеры: нет тестового окружения\n\n"
        "**Команды:**\n"
        "/my_status — проверить свой статус\n"
        "/skip_today — пропустить опрос сегодня\n\n"
        "📞 **Связь:** обратитесь к тимлиду команды"
    )
    
    kb = [
        [{"text": "⬅️ Назад", "callback_data": Action.HELP_RULES}],
    ]
    
    return {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }


def screen_leave_team_confirm(chat_id: int, team_name: str, message_id: Optional[int] = None) -> Dict:
    """Build leave team confirmation screen."""
    text = (
        f"🚪 Выход из команды\n\n"
        f"Вы уверены, что хотите выйти из команды «{team_name}»?\n\n"
        "После выхода вы перестанете получать опросы и уведомления."
    )
    kb = [
        [{"text": "✅ Да, выйти", "callback_data": Action.LEAVE_TEAM_CONFIRM}],
        [{"text": "❌ Отмена", "callback_data": Action.ROOT}],
    ]
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_switch_team_confirm(
    chat_id: int,
    current_team_name: str,
    new_team_name: str,
    new_team_id: str,
    token: str,
) -> Dict:
    """Build team switch confirmation screen when user already has a team."""
    text = (
        f"🔄 Переход в другую команду\n\n"
        f"Вы уже состоите в команде «{current_team_name}».\n\n"
        f"Хотите выйти из неё и присоединиться к команде «{new_team_name}»?\n\n"
        "⚠️ После перехода вы потеряете доступ к данным текущей команды."
    )
    # Encode team_id and token in callback data
    confirm_data = f"{Action.SWITCH_TEAM_CONFIRM_PREFIX}{new_team_id}_{token}"
    kb = [
        [{"text": "✅ Да, перейти", "callback_data": confirm_data}],
        [{"text": "❌ Остаться в текущей", "callback_data": Action.SWITCH_TEAM_CANCEL}],
    ]
    return {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
    }


def screen_team_rename_prompt(chat_id: int, current_name: str, message_id: Optional[int] = None) -> Dict:
    """Build team rename prompt screen."""
    text = (
        "✏️ Переименование команды\n\n"
        f"Текущее название: {current_name}\n\n"
        "Введите новое название команды:"
    )
    kb = [[{"text": "❌ Отмена", "callback_data": Action.TEAM}]]
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_role_select(chat_id: int, member_id: str, current_role: str, message_id: Optional[int] = None) -> Dict:
    """Build role selection screen for teamlead to change member role."""
    roles = [
        ("dev", "👨‍💻 Разработчик"),
        ("qa", "🧪 Тестировщик"),
        ("pm", "📋 Product Owner"),
    ]
    
    lines = [
        "🎭 Выберите роль участника:\n",
        f"Текущая роль: {get_role_display(current_role)}",
    ]
    
    kb = []
    for role_code, role_name in roles:
        if role_code == current_role:
            kb.append([{"text": f"✅ {role_name}", "callback_data": Action.NOOP}])
        else:
            kb.append([{"text": role_name, "callback_data": f"{Action.MEMBER_ROLE_SELECT_PREFIX}{member_id}:{role_code}"}])
    
    kb.append([{"text": "⬅️ Отмена", "callback_data": f"{Action.TEAM_MEMBER_PREFIX}{member_id}"}])
    
    payload = {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_display_name_prompt(chat_id: int, current_name: Optional[str] = None, message_id: Optional[int] = None) -> Dict:
    """Build display name input prompt screen."""
    if current_name:
        text = f"✏️ Изменение имени\n\nТекущее имя: {current_name}\n\nВведите новое отображаемое имя:"
    else:
        text = "✏️ Изменение имени\n\nВведите отображаемое имя:"
    
    kb = [[{"text": "❌ Отмена", "callback_data": Action.SETTINGS}]]
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_display_name_onboarding(
    chat_id: int,
    tg_name: Optional[str] = None,
    tg_username: Optional[str] = None,
    message_id: Optional[int] = None,
) -> Dict:
    """Build display name onboarding screen for new members."""
    text = "👋 **Как вас отображать в команде?**\n\nВыберите, как ваше имя будет показано в отчётах и дайджестах команды:"
    
    kb = []
    # Option 1: Use Telegram name
    if tg_name:
        kb.append([{"text": f"✅ Использовать «{tg_name}»", "callback_data": Action.DISPLAY_NAME_USE_TG}])
    # Option 2: Use @username
    if tg_username:
        kb.append([{"text": f"✅ Использовать @{tg_username}", "callback_data": Action.DISPLAY_NAME_USE_USERNAME}])
    # Option 3: Enter manually
    kb.append([{"text": "✏️ Ввести вручную", "callback_data": Action.DISPLAY_NAME_ENTER}])
    # Option 4: Skip
    kb.append([{"text": "⬅️ Пропустить", "callback_data": Action.DISPLAY_NAME_SKIP}])
    
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_error(chat_id: int, text: str, message_id: Optional[int] = None) -> dict:
    """Build error message screen."""
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": markup_main_menu(is_teamlead=False),
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_message(chat_id: int, text: str, message_id: Optional[int] = None) -> dict:
    """Build simple message screen with reply keyboard."""
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": get_reply_keyboard(),
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_request_sent(
    chat_id: int,
    sent_count: int,
    skipped_count: int,
    message_id: Optional[int] = None,
) -> dict:
    """Build screen showing request reports result."""
    if sent_count == 0:
        text = "📭 Нет участников для отправки напоминаний.\nВсе уже отчитались или не участвуют в опросах."
    else:
        text = (
            f"📨 **Запрос отчётов отправлен**\n\n"
            f"✅ Отправлено напоминаний: {sent_count}\n"
        )
        if skipped_count > 0:
            text += f"⏭️ Пропущено (уже отчитались): {skipped_count}\n"
        text += "\nУчастники получат напоминание заполнить daily-отчёт."
    
    kb = [[{"text": "⬅️ Назад", "callback_data": Action.TEAM}]]
    
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_jira_link(
    chat_id: int,
    jira_linked: bool,
    jira_display_name: Optional[str],
    message_id: Optional[int] = None,
) -> dict:
    """Build Jira account linking screen for user."""
    if jira_linked and jira_display_name:
        text = (
            f"🔗 **Привязка Jira**\n\n"
            f"✅ Аккаунт привязан: {jira_display_name}\n\n"
            "Вы можете отвязать аккаунт или привязать другой."
        )
        kb = [
            [{"text": "🔄 Привязать другой", "callback_data": Action.JIRA_LINK}],
            [{"text": "❌ Отвязать", "callback_data": Action.JIRA_UNLINK}],
            [{"text": "⬅️ Назад", "callback_data": Action.SETTINGS}],
        ]
    else:
        text = (
            "🔗 **Привязка Jira**\n\n"
            "❌ Аккаунт не привязан\n\n"
            "Введите ваш email в Jira или username.\n"
            "Бот найдёт ваш аккаунт и привяжет его."
        )
        kb = [[{"text": "⬅️ Назад", "callback_data": Action.SETTINGS}]]
    
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_jira_user_select(
    chat_id: int,
    users: list,
    message_id: Optional[int] = None,
) -> dict:
    """Build Jira user selection screen."""
    if not users:
        text = "❌ Пользователи не найдены.\n\nПопробуйте ввести другой email или имя."
        kb = [[{"text": "⬅️ Назад", "callback_data": Action.SETTINGS_JIRA}]]
    else:
        text = "Выберите ваш аккаунт Jira:"
        kb = []
        for user in users[:5]:  # Limit to 5 results
            account_id = user.get("accountId", "")
            display_name = user.get("displayName", "Unknown")
            email = user.get("emailAddress", "")
            label = f"{display_name}"
            if email:
                label += f" ({email})"
            kb.append([{"text": label, "callback_data": f"{Action.JIRA_SELECT_USER_PREFIX}{account_id}"}])
        kb.append([{"text": "⬅️ Назад", "callback_data": Action.SETTINGS_JIRA}])
    
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_jira_team_settings(
    chat_id: int,
    jira_connected: bool,
    base_url: Optional[str] = None,
    project_key: Optional[str] = None,
    board_name: Optional[str] = None,
    message_id: Optional[int] = None,
) -> dict:
    """Build Jira team settings screen for teamlead."""
    if jira_connected:
        text = (
            f"⚙️ **Настройки Jira**\n\n"
            f"✅ Подключено\n"
            f"🌐 URL: {base_url}\n"
            f"📁 Проект: {project_key}\n"
        )
        if board_name:
            text += f"📋 Доска: {board_name}\n"
        text += "\nВы можете переподключить или отключить Jira."
        kb = [
            [{"text": "🔄 Переподключить", "callback_data": Action.JIRA_SETUP_URL}],
            [{"text": "🗑️ Отключить Jira", "callback_data": Action.JIRA_DISCONNECT}],
            [{"text": "⬅️ Назад", "callback_data": Action.TEAM}],
        ]
    else:
        text = (
            "⚙️ **Настройки Jira**\n\n"
            "❌ Jira не подключена\n\n"
            "Для подключения потребуется:\n"
            "1. URL вашего Jira (например: https://company.atlassian.net)\n"
            "2. API Token (создать: id.atlassian.com/manage)\n"
            "3. Выбрать проект и доску\n\n"
            "Нажмите «Подключить» чтобы начать."
        )
        kb = [
            [{"text": "🔗 Подключить Jira", "callback_data": Action.JIRA_SETUP_URL}],
            [{"text": "⬅️ Назад", "callback_data": Action.TEAM}],
        ]
    
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_jira_setup_prompt(
    chat_id: int,
    step: str,
    message_id: Optional[int] = None,
) -> dict:
    """Build Jira setup prompt screen."""
    prompts = {
        "url": (
            "🌐 **Шаг 1: URL Jira**\n\n"
            "Введите URL вашего Jira:\n"
            "Например: `https://company.atlassian.net`"
        ),
        "email": (
            "📧 **Шаг 2: Email**\n\n"
            "Введите email вашего аккаунта Jira:\n"
            "(тот, от которого будет работать интеграция)"
        ),
        "token": (
            "🔑 **Шаг 3: API Token**\n\n"
            "Введите API Token:\n"
            "Создать можно здесь: id.atlassian.com/manage\n\n"
            "⚠️ Токен будет зашифрован и сохранён безопасно."
        ),
    }
    text = prompts.get(step, "Введите данные:")
    kb = [[{"text": "❌ Отмена", "callback_data": Action.TEAM_JIRA_SETTINGS}]]
    
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_jira_project_select(
    chat_id: int,
    projects: list,
    message_id: Optional[int] = None,
) -> dict:
    """Build Jira project selection screen."""
    if not projects:
        text = "❌ Проекты не найдены.\nПроверьте права доступа API Token."
        kb = [[{"text": "⬅️ Назад", "callback_data": Action.TEAM_JIRA_SETTINGS}]]
    else:
        text = "📁 **Выберите проект:**"
        kb = []
        for proj in projects[:10]:  # Limit to 10
            key = proj.get("key", "")
            name = proj.get("name", key)
            kb.append([{"text": f"{key} - {name}", "callback_data": f"{Action.JIRA_SETUP_PROJECT_PREFIX}{key}"}])
        kb.append([{"text": "❌ Отмена", "callback_data": Action.TEAM_JIRA_SETTINGS}])
    
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_jira_board_select(
    chat_id: int,
    boards: list,
    message_id: Optional[int] = None,
) -> dict:
    """Build Jira board selection screen."""
    text = "📋 **Выберите доску (для спринтов):**\n\nМожно пропустить, если не используете Scrum."
    kb = []
    for board in boards[:10]:  # Limit to 10
        board_id = board.get("id", 0)
        name = board.get("name", f"Board {board_id}")
        kb.append([{"text": name, "callback_data": f"{Action.JIRA_SETUP_BOARD_PREFIX}{board_id}"}])
    kb.append([{"text": "⏭️ Пропустить", "callback_data": f"{Action.JIRA_SETUP_BOARD_PREFIX}0"}])
    kb.append([{"text": "❌ Отмена", "callback_data": Action.TEAM_JIRA_SETTINGS}])
    
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_jira_setup_complete(
    chat_id: int,
    project_key: str,
    message_id: Optional[int] = None,
) -> dict:
    """Build Jira setup complete screen."""
    text = (
        f"✅ **Jira подключена!**\n\n"
        f"Проект: {project_key}\n\n"
        "Теперь участники команды могут привязать свои Jira-аккаунты "
        "в настройках (кнопка «🔗 Привязать Jira»).\n\n"
        "Бот будет:\n"
        "• Сверять статусы задач с отчётами\n"
        "• Показывать задачи в дайджестах\n"
        "• Выявлять расхождения"
    )
    kb = [[{"text": "👍 Отлично", "callback_data": Action.TEAM}]]
    
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


# ============================================================================
# Sprint Analytics Screens
# ============================================================================
def screen_sprint_info(
    chat_id: int,
    sprint_name: str,
    sprint_goal: Optional[str],
    start_date: Optional[str],
    end_date: Optional[str],
    total_issues: int,
    done_issues: int,
    in_progress_issues: int,
    message_id: Optional[int] = None,
) -> dict:
    """Build sprint info screen with progress."""
    progress_pct = (done_issues / total_issues * 100) if total_issues > 0 else 0
    progress_bar = "█" * int(progress_pct / 10) + "░" * (10 - int(progress_pct / 10))
    
    lines = [
        f"🏃 **Спринт: {sprint_name}**\n",
    ]
    if sprint_goal:
        lines.append(f"🎯 Цель: _{sprint_goal}_\n")
    if start_date and end_date:
        lines.append(f"📅 {start_date} — {end_date}\n")
    
    lines.extend([
        f"📊 **Прогресс:** {progress_pct:.0f}%",
        f"`{progress_bar}` {done_issues}/{total_issues}\n",
        f"✅ Завершено: {done_issues}",
        f"🔄 В работе: {in_progress_issues}",
        f"📋 Всего задач: {total_issues}",
    ])
    
    kb = [
        [{"text": "📋 Задачи спринта", "callback_data": Action.SPRINT_TASKS}],
        [{"text": "📈 Velocity", "callback_data": Action.SPRINT_VELOCITY}],
        [{"text": "⬅️ Назад", "callback_data": Action.ANALYTICS}],
    ]
    
    payload = {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_sprint_tasks(
    chat_id: int,
    tasks: list,
    message_id: Optional[int] = None,
) -> dict:
    """Build sprint tasks list screen.
    
    tasks: list of dicts with keys: key, summary, status, assignee, priority
    """
    if not tasks:
        text = "📋 Задачи спринта\n\n❌ Нет задач или спринт не настроен."
    else:
        lines = ["📋 Задачи текущего спринта:\n"]
        
        # Group by status
        by_status = {}
        for t in tasks:
            status = t.get("status", "Unknown")
            if status not in by_status:
                by_status[status] = []
            by_status[status].append(t)
        
        status_icons = {
            "To Do": "📋",
            "In Progress": "🔄",
            "In Review": "👀",
            "Done": "✅",
        }
        status_labels = {
            "To Do": "К выполнению",
            "In Progress": "В работе",
            "In Review": "На ревью",
            "Done": "Готово",
        }
        
        for status, items in by_status.items():
            icon = status_icons.get(status, "📌")
            label = status_labels.get(status, status)
            lines.append(f"\n{icon} {label} ({len(items)}):")
            # Show only task keys, compactly
            keys = [t.get("key", "") for t in items]
            lines.append(f"  {', '.join(keys)}")
        
        text = "\n".join(lines)
    
    kb = [
        [{"text": "🔄 Обновить", "callback_data": Action.SPRINT_TASKS}],
        [{"text": "⬅️ К спринту", "callback_data": Action.SPRINT_INFO}],
    ]
    
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_sprint_velocity(
    chat_id: int,
    current_sprint: str,
    current_done: int,
    current_total: int,
    avg_velocity: float,
    last_sprints: list,
    message_id: Optional[int] = None,
) -> dict:
    """Build velocity analytics screen.
    
    last_sprints: list of (sprint_name, completed_points)
    """
    lines = [
        "📈 **Velocity (скорость команды)**\n",
        f"🏃 Текущий спринт: {current_sprint}",
        f"   Выполнено: {current_done} / {current_total}\n",
        f"📊 Средняя velocity: **{avg_velocity:.1f}** задач/спринт\n",
    ]
    
    if last_sprints:
        lines.append("📜 **История:**")
        for name, done in last_sprints[-5:]:  # Last 5 sprints
            bar_len = min(int(done / 2), 10)
            bar = "█" * bar_len
            lines.append(f"  {name}: {bar} {done}")
    
    kb = [
        [{"text": "🔄 Обновить", "callback_data": Action.SPRINT_VELOCITY}],
        [{"text": "⬅️ К спринту", "callback_data": Action.SPRINT_INFO}],
    ]
    
    payload = {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


# ============================================================================
# PO Digest Screens (Epic-based analytics)
# ============================================================================
def screen_po_digest(
    chat_id: int,
    team_name: str,
    sprint_name: str,
    day_number: int,
    total_days: int,
    done_issues: int,
    wip_issues: int,
    todo_issues: int,
    total_issues: int,
    epics: list,  # List of EpicProgress objects or dicts
    at_risk_count: int,
    velocity: float,
    forecast_issues: int,
    message_id: Optional[int] = None,
) -> dict:
    """Build PO digest screen with Epic-based progress."""
    progress_pct = int((done_issues / total_issues * 100)) if total_issues else 0
    
    lines = [
        f"📌 **PO-дайджест • {sprint_name} (день {day_number}/{total_days})**",
        f"Команда: **{team_name}**\n",
    ]
    
    # Sprint goals / Epics summary
    if epics:
        lines.append("🎯 **Цели спринта (по эпикам):**")
        for i, epic in enumerate(epics[:5], 1):
            if isinstance(epic, dict):
                name = epic.get("epic_name", "Epic")
                done = epic.get("done_count", 0)
                total = epic.get("done_count", 0) + epic.get("wip_count", 0) + epic.get("todo_count", 0)
                pct = int((done / total * 100)) if total else 0
                emoji = epic.get("status_emoji", "🔵")
            else:
                name = epic.epic_name
                pct = epic.progress_percent
                done = epic.done_count
                total = epic.total
                emoji = epic.status_emoji
            lines.append(f"{i}. **{name}** — {pct}% ({done}/{total}) {emoji}")
        if len(epics) > 5:
            lines.append(f"   _...и ещё {len(epics) - 5} эпиков_")
        lines.append("")
    
    # Overall progress
    lines.extend([
        "📊 **Общий прогресс:**",
        f"• Stories Done: **{done_issues}/{total_issues} ({progress_pct}%)**",
        f"• WIP: {wip_issues} • To Do: {todo_issues}",
    ])
    
    # Risks
    if at_risk_count > 0:
        lines.append(f"\n⚠️ **Под риском:** {at_risk_count} эпиков")
    
    # Forecast
    lines.extend([
        "",
        "📦 **Прогноз:**",
        f"• Текущий темп: **{velocity:.1f}** задач/день",
        f"• Ожидаем к концу: **~{forecast_issues}** задач",
    ])
    
    if forecast_issues < total_issues:
        lines.append("• ⚠️ Риск срыва: **высокий**")
    else:
        lines.append("• ✅ Прогноз: **в плане**")
    
    kb = [
        [
            {"text": "📌 По эпикам", "callback_data": Action.PO_EPICS},
            {"text": "⚠️ Риски", "callback_data": Action.PO_RISKS},
        ],
        [
            {"text": "📦 Прогноз", "callback_data": Action.PO_FORECAST},
            {"text": "🔄 Обновить", "callback_data": Action.PO_DIGEST},
        ],
        [{"text": "⬅️ Назад", "callback_data": Action.ANALYTICS}],
    ]
    
    payload = {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_po_epics_list(
    chat_id: int,
    sprint_name: str,
    epics: list,
    message_id: Optional[int] = None,
) -> dict:
    """Build list of Epics with progress."""
    lines = [f"📌 **Эпики спринта ({sprint_name})**\n"]
    
    if not epics:
        lines.append("Эпики не найдены в спринте.")
    else:
        for i, epic in enumerate(epics, 1):
            if isinstance(epic, dict):
                key = epic.get("epic_key", "")
                name = epic.get("epic_name", "Epic")
                done = epic.get("done_count", 0)
                wip = epic.get("wip_count", 0)
                todo = epic.get("todo_count", 0)
                total = done + wip + todo
                pct = int((done / total * 100)) if total else 0
                emoji = epic.get("status_emoji", "🔵")
            else:
                key = epic.epic_key
                name = epic.epic_name
                done = epic.done_count
                wip = epic.wip_count
                todo = epic.todo_count
                total = epic.total
                pct = epic.progress_percent
                emoji = epic.status_emoji
            
            lines.append(f"{i}. **{name}** — {pct}% {emoji}")
            lines.append(f"   Done {done} / WIP {wip} / ToDo {todo}")
    
    kb = []
    # Add buttons for each epic (max 5)
    for epic in epics[:5]:
        key = epic.epic_key if hasattr(epic, 'epic_key') else epic.get("epic_key", "")
        name = epic.epic_name if hasattr(epic, 'epic_name') else epic.get("epic_name", "Epic")
        if key:
            kb.append([{"text": f"📋 {name[:25]}", "callback_data": f"po:epic:{key}"}])
    
    kb.append([{"text": "⬅️ Назад", "callback_data": Action.PO_DIGEST}])
    
    payload = {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_po_epic_details(
    chat_id: int,
    epic_key: str,
    epic_name: str,
    done_issues: list,
    wip_issues: list,
    todo_issues: list,
    blockers: list,
    message_id: Optional[int] = None,
) -> dict:
    """Build Epic details screen."""
    total = len(done_issues) + len(wip_issues) + len(todo_issues)
    pct = int((len(done_issues) / total * 100)) if total else 0
    
    emoji = "✅" if pct >= 80 else ("⚠️" if blockers else ("🟡" if pct >= 50 else "🔴"))
    
    lines = [
        f"📌 **{epic_key}** — {epic_name}",
        f"Прогресс: **{pct}% ({len(done_issues)}/{total})** {emoji}\n",
    ]
    
    if done_issues:
        lines.append(f"✅ **Done ({len(done_issues)}):**")
        for issue in done_issues[:5]:
            key = issue.get("key", "")
            summary = issue.get("summary", "")[:40]
            lines.append(f"  • `{key}` {summary}")
        if len(done_issues) > 5:
            lines.append(f"  _...и ещё {len(done_issues) - 5}_")
    
    if wip_issues:
        lines.append(f"\n▶️ **In Progress ({len(wip_issues)}):**")
        for issue in wip_issues[:5]:
            key = issue.get("key", "")
            summary = issue.get("summary", "")[:40]
            assignee = issue.get("assignee", "")
            lines.append(f"  • `{key}` {summary}")
            if assignee:
                lines.append(f"    👤 {assignee}")
    
    if todo_issues:
        lines.append(f"\n🕒 **To Do ({len(todo_issues)}):**")
        for issue in todo_issues[:3]:
            key = issue.get("key", "")
            summary = issue.get("summary", "")[:40]
            lines.append(f"  • `{key}` {summary}")
        if len(todo_issues) > 3:
            lines.append(f"  _...и ещё {len(todo_issues) - 3}_")
    
    if blockers:
        lines.append(f"\n🚧 **Блокеры ({len(blockers)}):**")
        for b in blockers[:3]:
            lines.append(f"  • `{b}`")
    
    kb = [
        [{"text": "⬅️ К эпикам", "callback_data": Action.PO_EPICS}],
        [{"text": "🏠 К дайджесту", "callback_data": Action.PO_DIGEST}],
    ]
    
    payload = {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_po_forecast(
    chat_id: int,
    sprint_name: str,
    total_issues: int,
    done_issues: int,
    days_passed: int,
    days_remaining: int,
    velocity: float,
    forecast_done: int,
    risk_factors: list,
    message_id: Optional[int] = None,
) -> dict:
    """Build forecast screen for PO."""
    lines = [
        f"📦 **Прогноз {sprint_name}**\n",
        f"План: **{total_issues}** задач",
        f"Done: **{done_issues}**",
        f"Осталось дней: **{days_remaining}**\n",
        f"**Темп (с начала):** {done_issues} done / {days_passed} дней = **{velocity:.2f}** задач/день",
        f"**Ожидаемо к концу:** {velocity:.2f} × {days_passed + days_remaining} = **~{forecast_done}** задач",
    ]
    
    if forecast_done >= total_issues:
        lines.append(f"**Вероятность выполнения:** ✅ высокая")
    elif forecast_done >= total_issues * 0.8:
        lines.append(f"**Вероятность выполнения:** 🟡 средняя")
    else:
        lines.append(f"**Вероятность выполнения:** ⚠️ низкая")
    
    if risk_factors:
        lines.append("\n**Что улучшит прогноз:**")
        for factor in risk_factors[:5]:
            lines.append(f"• {factor}")
    
    kb = [
        [{"text": "⚠️ Причины риска", "callback_data": Action.PO_RISKS}],
        [{"text": "⬅️ К дайджесту", "callback_data": Action.PO_DIGEST}],
    ]
    
    payload = {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_po_risks(
    chat_id: int,
    at_risk_epics: list,
    blockers: list,
    stale_issues: list,
    missing_reports: list,
    message_id: Optional[int] = None,
    forecast_risk: Optional[str] = None,
) -> dict:
    """Build risks screen for PO."""
    lines = ["⚠️ Риски спринта\n"]
    
    has_risks = False
    
    # Forecast-based risk (velocity)
    if forecast_risk:
        has_risks = True
        lines.append(f"📉 Риск срыва спринта:")
        lines.append(f"  • {escape_markdown(str(forecast_risk))}")
    
    if at_risk_epics:
        has_risks = True
        lines.append(f"\n🎯 Эпики под риском ({len(at_risk_epics)}):")
        for epic in at_risk_epics[:5]:
            name = epic.epic_name if hasattr(epic, 'epic_name') else epic.get("epic_name", "Epic")
            pct = epic.progress_percent if hasattr(epic, 'progress_percent') else epic.get("progress_percent", 0)
            lines.append(f"  • {escape_markdown(str(name))} — {pct}%")
    
    if blockers:
        has_risks = True
        lines.append(f"\n🚧 Блокеры ({len(blockers)}):")
        for b in blockers[:5]:
            lines.append(f"  • {escape_markdown(str(b))}")
    
    if stale_issues:
        has_risks = True
        lines.append(f"\n🕐 Зависшие задачи ({len(stale_issues)}):")
        for issue in stale_issues[:3]:
            lines.append(f"  • {escape_markdown(str(issue))}")
    
    if missing_reports:
        has_risks = True
        lines.append(f"\n⏰ Нет отчётов ({len(missing_reports)}):")
        for name in missing_reports[:3]:
            lines.append(f"  • {escape_markdown(str(name))}")
    
    if not has_risks:
        lines.append("✅ Критических рисков не обнаружено")
    
    kb = [
        [{"text": "⬅️ К дайджесту", "callback_data": Action.PO_DIGEST}],
    ]
    
    payload = {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_daily_with_jira_status(
    chat_id: int,
    parse_result,
    jira_mismatches: list,
    message_id: Optional[int] = None,
) -> dict:
    """Build daily report confirmation with Jira status verification.
    
    jira_mismatches: list of (task_id, reported_status, jira_status)
    """
    lines = [
        "📝 **Предпросмотр отчёта**\n",
        f"Вчера: {len(parse_result.tasks_yesterday)} задач",
        f"Сегодня: {len(parse_result.tasks_today)} задач",
        f"Блокеры: {len(parse_result.blockers)}",
    ]
    
    if jira_mismatches:
        lines.append("\n⚠️ **Расхождения с Jira:**")
        for task_id, reported, jira_status in jira_mismatches:
            lines.append(f"  • `{task_id}`: вы указали _{reported}_, в Jira: _{jira_status}_")
    else:
        lines.append("\n✅ Статусы задач совпадают с Jira")
    
    lines.append("\nНажмите «Подтвердить» или «Отредактировать».")
    
    kb = [
        [{"text": "✅ Подтвердить отправку", "callback_data": Action.CONFIRM}],
        [{"text": "✏️ Отредактировать", "callback_data": Action.EDIT}],
    ]
    
    payload = {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_jira_task_confirm(
    chat_id: int,
    task_idx: int,
    report_text: str,
    matched_key: str,
    matched_summary: str,
    confidence: float,
    candidates: list = None,
    message_id: Optional[int] = None,
) -> dict:
    """Build Jira task match confirmation screen."""
    conf_pct = int(confidence * 100)
    
    lines = [
        "🔗 Сопоставление с Jira\n",
        f"📝 Ваш текст: {report_text[:100]}",
        "",
        f"🎯 Найдена задача: {matched_key}",
        f"   {matched_summary[:80]}",
        f"   Уверенность: {conf_pct}%",
        "",
        "Это правильная задача?",
    ]
    
    kb = [
        [
            {"text": "✅ Да", "callback_data": f"{Action.JIRA_CONFIRM_MATCH_PREFIX}{task_idx}:{matched_key}"},
            {"text": "❌ Нет", "callback_data": f"{Action.JIRA_REJECT_MATCH_PREFIX}{task_idx}"},
        ],
    ]
    
    # Add alternative candidates if available
    if candidates:
        kb.append([{"text": "📋 Выбрать другую задачу:", "callback_data": Action.NOOP}])
        for c in candidates[:4]:
            if c.key != matched_key:
                kb.append([{
                    "text": f"{c.key}: {c.summary[:40]}...",
                    "callback_data": f"{Action.JIRA_SELECT_TASK_PREFIX}{task_idx}:{c.key}",
                }])
    
    kb.append([{"text": "⏭ Пропустить", "callback_data": f"{Action.JIRA_REJECT_MATCH_PREFIX}{task_idx}"}])
    
    payload = {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_jira_task_select(
    chat_id: int,
    task_idx: int,
    report_text: str,
    candidates: list,
    message_id: Optional[int] = None,
) -> dict:
    """Build Jira task selection screen when no confident match found."""
    lines = [
        "🔗 Выберите задачу Jira\n",
        f"📝 Ваш текст: {report_text[:100]}",
        "",
        "К какой задаче относится этот пункт?",
    ]
    
    kb = []
    for c in candidates[:6]:
        kb.append([{
            "text": f"{c.key}: {c.summary[:45]}",
            "callback_data": f"{Action.JIRA_SELECT_TASK_PREFIX}{task_idx}:{c.key}",
        }])
    
    kb.append([{"text": "⏭ Не связывать", "callback_data": f"{Action.JIRA_REJECT_MATCH_PREFIX}{task_idx}"}])
    
    payload = {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


# ============================================================================
# Enhanced Daily Report Screens (with Jira status and actions)
# ============================================================================
def screen_daily_result(
    chat_id: int,
    result_text: str,
    actions: list = None,
    message_id: Optional[int] = None,
) -> dict:
    """Build daily report result screen with action buttons.
    
    Args:
        chat_id: Telegram chat ID
        result_text: Formatted result text from processor
        actions: List of ActionSuggested objects with action buttons
        message_id: Optional message ID for editing
    """
    kb = []
    
    if actions:
        for action in actions[:6]:  # Limit to 6 buttons
            action_type = getattr(action, 'action_type', '')
            action_id = getattr(action, 'action_id', '')
            label = getattr(action, 'label', 'Действие')
            
            if action_type == "create_backlog":
                kb.append([{"text": label, "callback_data": f"{Action.DAILY_CREATE_BACKLOG_PREFIX}{action_id}"}])
            elif action_type == "add_to_sprint":
                issue_key = getattr(action, 'issue_key', '')
                kb.append([{"text": label, "callback_data": f"{Action.DAILY_ADD_SPRINT_PREFIX}{issue_key}"}])
            elif action_type == "close_issue":
                issue_key = getattr(action, 'issue_key', '')
                kb.append([{"text": label, "callback_data": f"{Action.DAILY_CLOSE_ISSUE_PREFIX}{issue_key}"}])
            elif action_type == "select_issue":
                item_idx = getattr(action, 'item_index', 0)
                kb.append([{"text": label, "callback_data": f"{Action.DAILY_FIND_SIMILAR_PREFIX}{item_idx}"}])
    
    kb.append([{"text": "🏠 В меню", "callback_data": Action.ROOT}])
    
    payload = {
        "chat_id": chat_id,
        "text": result_text,
        "reply_markup": {"inline_keyboard": kb},
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_daily_not_found_actions(
    chat_id: int,
    issue_key: str,
    item_text: str,
    item_idx: int,
    message_id: Optional[int] = None,
) -> dict:
    """Build screen for handling not found Jira task."""
    text = (
        f"⚠️ Задача не найдена: **{issue_key}**\n\n"
        f"📝 Ваш текст: _{item_text[:80]}_\n\n"
        "Что сделать?"
    )
    
    kb = [
        [{"text": "🔍 Найти похожее", "callback_data": f"{Action.DAILY_FIND_SIMILAR_PREFIX}{item_idx}"}],
        [{"text": "➕ Создать в Backlog", "callback_data": f"{Action.DAILY_CREATE_BACKLOG_PREFIX}{item_idx}"}],
        [{"text": "🚫 Игнорировать", "callback_data": f"{Action.DAILY_IGNORE_PREFIX}{item_idx}"}],
        [{"text": "⬅️ Назад", "callback_data": Action.ROOT}],
    ]
    
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_daily_out_of_sprint(
    chat_id: int,
    issue_key: str,
    issue_summary: str,
    is_teamlead: bool = False,
    message_id: Optional[int] = None,
) -> dict:
    """Build screen for task found but not in sprint."""
    text = (
        f"⚠️ Задача не в текущем спринте\n\n"
        f"🔑 **{issue_key}**\n"
        f"📝 _{issue_summary[:60]}_\n\n"
        "Это незапланированная работа. Что сделать?"
    )
    
    kb = [
        [{"text": "📌 Оставить в Backlog", "callback_data": f"{Action.DAILY_IGNORE_PREFIX}{issue_key}"}],
    ]
    
    if is_teamlead:
        kb.append([{"text": "➕ Добавить в спринт", "callback_data": f"{Action.DAILY_ADD_SPRINT_PREFIX}{issue_key}"}])
    else:
        kb.append([{"text": "📨 Запросить добавление в спринт", "callback_data": f"{Action.DAILY_ADD_SPRINT_PREFIX}{issue_key}"}])
    
    kb.append([{"text": "⬅️ Назад", "callback_data": Action.ROOT}])
    
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_daily_status_mismatch(
    chat_id: int,
    issue_key: str,
    issue_summary: str,
    user_intent: str,
    jira_status: str,
    message_id: Optional[int] = None,
) -> dict:
    """Build screen for status mismatch between report and Jira."""
    text = (
        f"⚠️ Конфликт статуса!\n\n"
        f"🔑 **{issue_key}** _{issue_summary[:50]}_\n\n"
        f"📊 В Jira: {jira_status}\n"
        f"💬 Вы написали: {user_intent}\n\n"
        "Что сделать?"
    )
    
    kb = [
        [{"text": "✅ Закрыть в Jira", "callback_data": f"{Action.DAILY_CLOSE_ISSUE_PREFIX}{issue_key}"}],
        [{"text": "📝 Только комментарий", "callback_data": f"{Action.DAILY_IGNORE_PREFIX}{issue_key}"}],
        [{"text": "❌ Это ошибка", "callback_data": Action.ROOT}],
    ]
    
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_daily_wrong_assignee(
    chat_id: int,
    issue_key: str,
    issue_summary: str,
    current_assignee: str,
    message_id: Optional[int] = None,
) -> dict:
    """Build screen for task assigned to someone else."""
    text = (
        f"ℹ️ Задача назначена на другого\n\n"
        f"🔑 **{issue_key}** _{issue_summary[:50]}_\n\n"
        f"👤 Assignee: {current_assignee}\n"
        f"💬 Вы сообщаете о работе над ней\n\n"
        "Что сделать?"
    )
    
    kb = [
        [{"text": "📝 Добавить комментарий", "callback_data": f"{Action.DAILY_IGNORE_PREFIX}{issue_key}"}],
        [{"text": "🔄 Переназначить на меня", "callback_data": f"{Action.DAILY_REASSIGN_PREFIX}{issue_key}"}],
        [{"text": "❌ Это ошибка", "callback_data": Action.ROOT}],
    ]
    
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_blocker_escalated(
    chat_id: int,
    blocker_text: str,
    severity: str,
    blocker_type: str,
    jira_ticket: str = None,
    message_id: Optional[int] = None,
) -> dict:
    """Build screen showing blocker was escalated."""
    severity_emoji = "🔴" if severity == "critical" else "🟠" if severity == "high" else "🟡"
    
    lines = [
        f"🚨 Блокер эскалирован!\n",
        f"{severity_emoji} Критичность: {severity}",
        f"📁 Тип: {blocker_type}",
        f"📝 _{blocker_text[:100]}_",
        "",
        "✅ Тимлид уведомлён",
    ]
    
    if jira_ticket:
        lines.append(f"🔗 Создан тикет: {jira_ticket}")
    
    kb = [
        [{"text": "🏠 В меню", "callback_data": Action.ROOT}],
    ]
    
    payload = {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


# ============================================================================
# Guided Daily Flow Screens
# ============================================================================

def screen_daily_mode_select(
    chat_id: int,
    has_jira: bool = False,
    sprint_task_count: int = 0,
    message_id: Optional[int] = None,
) -> dict:
    """Build daily mode selection screen."""
    lines = [
        "📝 **Daily Stand-up**\n",
        "Выберите способ заполнения:\n",
    ]
    
    kb = []
    
    if has_jira and sprint_task_count > 0:
        lines.append(f"📋 В спринте: {sprint_task_count} задач")
        kb.append([{"text": "📋 Выбрать из спринта", "callback_data": Action.DAILY_MODE_SELECT}])
    
    kb.append([{"text": "✏️ Написать текстом", "callback_data": Action.DAILY_MODE_TEXT}])
    kb.append([{"text": "⬅️ Назад", "callback_data": Action.ROOT}])
    
    payload = {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def _build_daily_summary_header(
    selected_yesterday: list,
    selected_today: list,
    blocker_status: str = None,  # None = not set, "none" = no blockers, "has" = has blocker text
) -> list:
    """Build summary header lines for daily screens."""
    lines = ["📝 **Daily отчёт**\n"]
    
    # Yesterday status
    if selected_yesterday:
        lines.append(f"✅ Вчера: {len(selected_yesterday)} задач")
    else:
        lines.append("⬜ Вчера: не выбрано")
    
    # Today status
    if selected_today:
        lines.append(f"✅ Сегодня: {len(selected_today)} задач")
    else:
        lines.append("⬜ Сегодня: не выбрано")
    
    # Blocker status
    if blocker_status == "none":
        lines.append("✅ Блокеры: нет")
    elif blocker_status == "has":
        lines.append("⚠️ Блокеры: есть")
    else:
        lines.append("⬜ Блокеры: не указано")
    
    return lines


def _build_daily_tab_navigation(active_tab: str, blocker_status: str = None) -> list:
    """Build tab navigation buttons for daily screens.
    
    Args:
        active_tab: "yesterday", "today", or "blockers"
        blocker_status: None = not set, "none" = no blockers, "has" = has blocker
    
    Returns:
        List of keyboard rows for navigation
    """
    # Tab buttons with active indicator
    tab_row = []
    
    if active_tab == "yesterday":
        tab_row.append({"text": "▶️ 📋 Вчера", "callback_data": Action.NOOP})
    else:
        tab_row.append({"text": "📋 Вчера", "callback_data": Action.DAILY_STEP_YESTERDAY})
    
    if active_tab == "today":
        tab_row.append({"text": "▶️ 📅 Сегодня", "callback_data": Action.NOOP})
    else:
        tab_row.append({"text": "📅 Сегодня", "callback_data": Action.DAILY_STEP_TODAY})
    
    if active_tab == "blockers":
        tab_row.append({"text": "▶️ 🚧 Блокеры", "callback_data": Action.NOOP})
    else:
        tab_row.append({"text": "🚧 Блокеры", "callback_data": Action.DAILY_STEP_BLOCKERS})
    
    kb = [tab_row]
    
    # Add submit button if blockers are set
    if blocker_status in ("none", "has"):
        kb.append([{"text": "✅ Отправить", "callback_data": Action.DAILY_GUIDED_CONFIRM}])
    
    # Back to daily mode selection (not main menu)
    kb.append([{"text": "⬅️ Назад", "callback_data": Action.DAILY}])
    
    return kb


def screen_daily_select_tasks(
    chat_id: int,
    step: str,  # "yesterday" or "today"
    tasks: list,  # List of (issue_key, summary, is_selected)
    selected_yesterday: list = None,
    selected_today: list = None,
    blocker_status: str = None,  # None, "none", or "has"
    message_id: Optional[int] = None,
) -> dict:
    """Build task selection screen for guided daily flow with tab navigation."""
    selected_yesterday = selected_yesterday or []
    selected_today = selected_today or []
    
    # Summary header
    lines = _build_daily_summary_header(selected_yesterday, selected_today, blocker_status)
    lines.append("")
    
    # Section content
    if step == "yesterday":
        lines.append("📋 **Вчера** — что сделали?")
        prefix = Action.DAILY_SELECT_YESTERDAY_PREFIX
    else:
        lines.append("📅 **Сегодня** — что планируете?")
        prefix = Action.DAILY_SELECT_TODAY_PREFIX
    lines.append("")
    
    kb = []
    
    # Task buttons (max 8 per screen)
    for issue_key, summary, is_selected in tasks[:8]:
        emoji = "✅" if is_selected else "⬜"
        short_summary = summary[:30] + "..." if len(summary) > 30 else summary
        kb.append([{
            "text": f"{emoji} {issue_key}: {short_summary}",
            "callback_data": f"{prefix}{issue_key}"
        }])
    
    # Search button
    kb.append([{"text": "🔎 Поиск другой задачи", "callback_data": Action.DAILY_SEARCH}])
    
    # Tab navigation
    kb.extend(_build_daily_tab_navigation(step, blocker_status))
    
    payload = {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_daily_blockers(
    chat_id: int,
    selected_yesterday: list,
    selected_today: list,
    blocker_status: str = None,  # None, "none", or "has"
    message_id: Optional[int] = None,
) -> dict:
    """Build blockers question screen with tab navigation."""
    # Summary header
    lines = _build_daily_summary_header(selected_yesterday, selected_today, blocker_status)
    lines.append("")
    
    # Section content
    lines.append("🚧 **Блокеры** — есть ли проблемы?")
    lines.append("")
    lines.append("Выберите один из вариантов:")
    
    kb = [
        [
            {"text": "✅ Нет блокеров", "callback_data": Action.DAILY_BLOCKERS_NONE},
            {"text": "⚠️ Есть блокер", "callback_data": Action.DAILY_BLOCKERS_HAVE},
        ],
    ]
    
    # Tab navigation
    kb.extend(_build_daily_tab_navigation("blockers", blocker_status))
    
    payload = {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_daily_blocker_input(chat_id: int) -> dict:
    """Prompt user to describe blocker."""
    return {
        "chat_id": chat_id,
        "text": (
            "⚠️ Опишите блокер:\n\n"
            "Напишите что мешает работе.\n"
            "Если блокер связан с задачей, укажите её ключ (например NEUR-5)."
        ),
        "parse_mode": "Markdown",
    }


def screen_daily_guided_confirm(
    chat_id: int,
    selected_yesterday: list,  # List of (issue_key, summary)
    selected_today: list,
    blocker_text: str = None,
    message_id: Optional[int] = None,
) -> dict:
    """Build confirmation screen for guided daily."""
    lines = ["📝 **Подтверждение Daily**\n"]
    
    lines.append("**Вчера:**")
    if selected_yesterday:
        for key, summary in selected_yesterday:
            lines.append(f"  • {key}: {summary[:40]}")
    else:
        lines.append("  _нет задач_")
    
    lines.append("")
    lines.append("**Сегодня:**")
    if selected_today:
        for key, summary in selected_today:
            lines.append(f"  • {key}: {summary[:40]}")
    else:
        lines.append("  _нет задач_")
    
    lines.append("")
    lines.append("**Блокеры:**")
    if blocker_text:
        lines.append(f"  ⚠️ {blocker_text[:60]}")
    else:
        lines.append("  ✅ нет")
    
    kb = [
        [{"text": "✅ Отправить", "callback_data": Action.DAILY_GUIDED_CONFIRM}],
        [{"text": "✏️ Изменить", "callback_data": Action.DAILY_STEP_YESTERDAY}],
        [{"text": "❌ Отмена", "callback_data": Action.ROOT}],
    ]
    
    payload = {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_daily_success(
    chat_id: int,
    commented_keys: list,  # Tasks where comment was added
    created_keys: list,  # New tasks created
    unmatched_count: int = 0,
    message_id: Optional[int] = None,
) -> dict:
    """Build success screen after daily submission."""
    lines = ["✅ **Daily отправлен!**\n"]
    
    if commented_keys:
        lines.append("📋 Комментарии добавлены:")
        for key in commented_keys:
            lines.append(f"  • {key} ✓")
    
    if created_keys:
        lines.append("")
        lines.append("🆕 Созданы задачи:")
        for key in created_keys:
            lines.append(f"  • {key}")
    
    if unmatched_count > 0:
        lines.append("")
        lines.append(f"⚠️ Не сопоставлено: {unmatched_count}")
    
    kb = [[{"text": "🏠 В меню", "callback_data": Action.ROOT}]]
    
    if unmatched_count > 0:
        kb.insert(0, [{"text": "🔧 Разобрать", "callback_data": Action.DAILY_RESULT_DETAILS}])
    
    payload = {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


# Day names for poll settings
DAY_NAMES = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]


def screen_poll_settings(
    chat_id: int,
    poll_enabled: bool,
    poll_days: int,
    daily_time: str,
    timezone_str: str,
    member_count: int,
    reporting_count: int,
    message_id: Optional[int] = None,
) -> dict:
    """Build poll settings overview screen for teamlead."""
    status = "✅ Включены" if poll_enabled else "🚫 Выключены"
    
    # Format poll days
    days_list = []
    for i in range(7):
        if poll_days & (1 << i):
            days_list.append(DAY_NAMES[i])
    days_str = ", ".join(days_list) if days_list else "не выбраны"
    
    lines = [
        "⚙️ **Настройки опросов**\n",
        f"📊 Статус: {status}",
        f"👥 Опрашиваем: {reporting_count}/{member_count}",
        f"🗓 Дни: {days_str}",
        f"⏰ Время: {daily_time}",
        f"🌍 Таймзона: {timezone_str}",
    ]
    
    kb = [
        [{"text": "👥 Кого опрашивать", "callback_data": Action.POLL_WHO}],
        [{"text": "🗓 Расписание", "callback_data": Action.POLL_SCHEDULE}],
    ]
    
    # Enable/disable toggle
    if poll_enabled:
        kb.append([{"text": "🚫 Выключить опросы", "callback_data": Action.POLL_ENABLED_OFF}])
    else:
        kb.append([{"text": "✅ Включить опросы", "callback_data": Action.POLL_ENABLED_ON}])
    
    kb.append([{"text": "⬅️ Назад", "callback_data": Action.TEAM}])
    
    payload = {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_poll_who(
    chat_id: int,
    members: list,  # List of (user_id, display_name, should_report)
    message_id: Optional[int] = None,
) -> dict:
    """Build 'who to poll' screen with member toggles."""
    reporting = sum(1 for _, _, sr in members if sr)
    
    lines = [
        "👥 **Кого опрашивать**\n",
        f"Выбрано: {reporting}/{len(members)}",
        "",
        "Нажмите на участника чтобы переключить:",
    ]
    
    kb = []
    for user_id, name, should_report in members:
        emoji = "✅" if should_report else "🚫"
        kb.append([{
            "text": f"{emoji} {name}",
            "callback_data": f"{Action.POLL_TOGGLE_MEMBER_PREFIX}{user_id}"
        }])
    
    kb.append([{"text": "⬅️ Назад", "callback_data": Action.POLL_SETTINGS}])
    
    payload = {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


def screen_poll_schedule(
    chat_id: int,
    poll_days: int,
    daily_time: str,
    timezone_str: str,
    message_id: Optional[int] = None,
) -> dict:
    """Build schedule settings screen with day toggles."""
    # Format current days
    days_list = []
    for i in range(7):
        if poll_days & (1 << i):
            days_list.append(DAY_NAMES[i])
    days_str = ", ".join(days_list) if days_list else "не выбраны"
    
    lines = [
        "🗓 **Расписание опросов**\n",
        f"Дни: {days_str}",
        f"⏰ Время: {daily_time}",
        f"🌍 Таймзона: {timezone_str}",
        "",
        "Выберите дни недели:",
    ]
    
    # Day toggle buttons (2 rows: Mon-Thu, Fri-Sun)
    day_row1 = []
    day_row2 = []
    for i in range(7):
        is_selected = bool(poll_days & (1 << i))
        emoji = "✅" if is_selected else "⬜"
        btn = {"text": f"{emoji} {DAY_NAMES[i]}", "callback_data": f"{Action.POLL_DAYS_PREFIX}{i}"}
        if i < 4:
            day_row1.append(btn)
        else:
            day_row2.append(btn)
    
    kb = [day_row1, day_row2]
    
    # Quick actions
    kb.append([
        {"text": "📅 Будни", "callback_data": Action.POLL_DAYS_WEEKDAYS},
        {"text": "📆 Все дни", "callback_data": Action.POLL_DAYS_ALL},
        {"text": "🗑 Очистить", "callback_data": Action.POLL_DAYS_CLEAR},
    ])
    
    # Time and timezone
    kb.append([
        {"text": f"⏰ {daily_time}", "callback_data": Action.SETTINGS_TIME},
        {"text": f"🌍 {timezone_str[:15]}", "callback_data": Action.SETTINGS_TZ},
    ])
    
    kb.append([{"text": "⬅️ Назад", "callback_data": Action.POLL_SETTINGS}])
    
    payload = {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "reply_markup": {"inline_keyboard": kb},
        "parse_mode": "Markdown",
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return payload


__all__ = [
    "get_reply_keyboard",
    "markup_main_menu",
    "markup_team_menu",
    "markup_settings",
    "markup_time_picker",
    "markup_timezone_picker",
    "markup_invite",
    "markup_daily_preview",
    "screen_start",
    "screen_main_menu",
    "screen_main_menu_no_team",
    "screen_status",
    "screen_team_menu",
    "screen_analytics_menu",
    "screen_settings",
    "screen_time_picker",
    "screen_timezone_picker",
    "screen_team_members",
    "screen_member_details",
    "screen_team_stats",
    "screen_invite",
    "screen_daily_prompt",
    "screen_daily_disabled",
    "screen_daily_preview",
    "screen_daily_with_jira_status",
    "screen_team_digest",
    "screen_personal_digest",
    "screen_risks",
    "screen_blockers",
    "screen_blocker_card",
    "screen_escalation_menu",
    "screen_daily_tabs",
    "screen_overdue",
    "screen_request_sent",
    "screen_jira_link",
    "screen_jira_user_select",
    "screen_jira_team_settings",
    "screen_jira_setup_prompt",
    "screen_jira_project_select",
    "screen_jira_board_select",
    "screen_jira_setup_complete",
    "screen_sprint_info",
    "screen_sprint_tasks",
    "screen_sprint_velocity",
    "screen_help",
    "screen_error",
    "screen_message",
    "screen_leave_team_confirm",
    "screen_display_name_prompt",
    "screen_team_rename_prompt",
    "screen_role_select",
    "screen_jira_task_confirm",
    "screen_jira_task_select",
    "format_invite_expires",
    "screen_daily_result",
    "screen_daily_not_found_actions",
    "screen_daily_out_of_sprint",
    "screen_daily_status_mismatch",
    "screen_daily_wrong_assignee",
    "screen_blocker_escalated",
    "screen_daily_mode_select",
    "screen_daily_select_tasks",
    "screen_daily_blockers",
    "screen_daily_blocker_input",
    "screen_daily_guided_confirm",
    "screen_daily_success",
    "screen_poll_settings",
    "screen_poll_who",
    "screen_poll_schedule",
    "DAY_NAMES",
]
