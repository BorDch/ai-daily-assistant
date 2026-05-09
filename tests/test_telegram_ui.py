"""Smoke tests for Telegram UI components.

Tests:
- Callback data parsing
- Action routing
- Screen payload rendering
- Deterministic team selection
"""
import pytest
from datetime import datetime, timezone, timedelta

from src.integrations.telegram.constants import (
    Action,
    ReplyButton,
    UIState,
    TIME_SLOTS,
    TIMEZONE_MAP,
    TIMEZONE_CODE_TO_NAME,
    TIMEZONE_NAME_TO_CODE,
    get_role_display,
)
from src.integrations.telegram.screens import (
    get_reply_keyboard,
    markup_main_menu,
    markup_team_menu,
    markup_settings,
    markup_time_picker,
    markup_timezone_picker,
    markup_invite,
    screen_start,
    screen_main_menu,
    screen_main_menu_no_team,
    screen_settings,
    screen_time_picker,
    screen_timezone_picker,
    screen_team_members,
    screen_invite,
    screen_help,
    format_invite_expires,
    screen_blockers,
    screen_digest_members_list,
    screen_digest_member_card,
    screen_risks,
)


class TestConstants:
    """Test constants module."""

    def test_time_slots_48_entries(self):
        """Time slots should have 48 entries (24h * 2 per hour)."""
        assert len(TIME_SLOTS) == 48

    def test_time_slots_format(self):
        """Time slots should be in HH:MM format."""
        for slot in TIME_SLOTS:
            assert len(slot) == 5
            assert slot[2] == ":"
            hours, minutes = slot.split(":")
            assert 0 <= int(hours) <= 23
            assert int(minutes) in (0, 30)

    def test_timezone_map_has_utc(self):
        """Timezone map should include UTC."""
        assert "utc" in TIMEZONE_MAP
        assert TIMEZONE_MAP["utc"] == "UTC"

    def test_timezone_reverse_map(self):
        """Reverse timezone map should work correctly."""
        for code, name in TIMEZONE_MAP.items():
            assert TIMEZONE_NAME_TO_CODE.get(name) == code

    def test_role_display(self):
        """Role display should return human-readable names."""
        assert get_role_display("dev") == "Разработчик"
        assert get_role_display("qa") == "Тестировщик"
        assert get_role_display("teamlead") == "Тимлид"
        assert get_role_display("unknown") == "unknown"


class TestCallbackDataParsing:
    """Test callback data action parsing."""

    def test_action_constants_are_strings(self):
        """All action constants should be strings."""
        assert isinstance(Action.ROOT, str)
        assert isinstance(Action.DAILY, str)
        assert isinstance(Action.SETTINGS, str)

    def test_action_prefixes_end_with_colon(self):
        """Action prefixes should end with colon for proper parsing."""
        assert Action.INVITE_SHOW_PREFIX.endswith(":")
        assert Action.INVITE_NEW_PREFIX.endswith(":")
        assert Action.SETTINGS_TIME_PAGE_PREFIX.endswith(":")
        assert Action.SETTINGS_SET_TIME_PREFIX.endswith(":")

    def test_parse_time_from_callback(self):
        """Should parse time from callback data."""
        callback = f"{Action.SETTINGS_SET_TIME_PREFIX}14:30"
        time_str = callback[len(Action.SETTINGS_SET_TIME_PREFIX):]
        assert time_str == "14:30"

    def test_parse_timezone_from_callback(self):
        """Should parse timezone code from callback data."""
        callback = f"{Action.SETTINGS_SET_TZ_PREFIX}msk"
        tz_code = callback[len(Action.SETTINGS_SET_TZ_PREFIX):]
        assert tz_code == "msk"
        assert TIMEZONE_CODE_TO_NAME[tz_code] == "Europe/Moscow"

    def test_parse_page_from_callback(self):
        """Should parse page number from callback data."""
        callback = f"{Action.SETTINGS_TIME_PAGE_PREFIX}2"
        page = int(callback[len(Action.SETTINGS_TIME_PAGE_PREFIX):])
        assert page == 2

    def test_parse_invite_role_from_callback(self):
        """Should parse role from invite callback."""
        callback = f"{Action.INVITE_SHOW_PREFIX}qa"
        role = callback[len(Action.INVITE_SHOW_PREFIX):]
        assert role == "qa"


class TestScreenRendering:
    """Test screen payload rendering."""

    def test_reply_keyboard_structure(self):
        """Reply keyboard should have correct structure."""
        kb = get_reply_keyboard()
        assert "keyboard" in kb
        assert "resize_keyboard" in kb
        assert kb["resize_keyboard"] is True
        assert len(kb["keyboard"]) == 1
        assert len(kb["keyboard"][0]) == 3
        assert ReplyButton.MENU in kb["keyboard"][0]

    def test_screen_start_has_reply_keyboard(self):
        """Start screen should have reply keyboard."""
        payload = screen_start(chat_id=123)
        assert payload["chat_id"] == 123
        assert "text" in payload
        assert "reply_markup" in payload
        assert "keyboard" in payload["reply_markup"]

    def test_screen_main_menu_with_message_id(self):
        """Main menu with message_id should include it for editing."""
        payload = screen_main_menu(
            chat_id=123,
            team_name="Test Team",
            role="dev",
            status="active",
            participates=True,
            daily_time="10:00",
            timezone_str="UTC",
            is_teamlead=False,
            message_id=456,
        )
        assert payload["message_id"] == 456
        assert "inline_keyboard" in payload["reply_markup"]

    def test_screen_main_menu_without_message_id(self):
        """Main menu without message_id should not include it."""
        payload = screen_main_menu(
            chat_id=123,
            team_name="Test Team",
            role="dev",
            status="active",
            participates=True,
            daily_time="10:00",
            timezone_str="UTC",
            is_teamlead=False,
        )
        assert "message_id" not in payload

    def test_screen_main_menu_teamlead_has_team_button(self):
        """Main menu for teamlead should have team button."""
        payload = screen_main_menu(
            chat_id=123,
            team_name="Test",
            role="teamlead",
            status="active",
            participates=True,
            daily_time="10:00",
            timezone_str="UTC",
            is_teamlead=True,
        )
        kb = payload["reply_markup"]["inline_keyboard"]
        # Flatten and check for team button
        all_buttons = [btn for row in kb for btn in row]
        team_buttons = [b for b in all_buttons if b.get("callback_data") == Action.TEAM]
        assert len(team_buttons) == 1

    def test_screen_settings_participation_text(self):
        """Settings screen should show correct participation status."""
        payload_yes = screen_settings(
            chat_id=123,
            daily_time="10:00",
            timezone_str="UTC",
            participates=True,
        )
        assert "да" in payload_yes["text"]

        payload_no = screen_settings(
            chat_id=123,
            daily_time="10:00",
            timezone_str="UTC",
            participates=False,
        )
        assert "нет" in payload_no["text"]


class TestTimezonePicker:
    """Test timezone picker functionality."""

    def test_markup_timezone_picker_pagination(self):
        """Timezone picker should have proper pagination."""
        page0 = markup_timezone_picker(page=0, page_size=8)
        kb = page0["inline_keyboard"]
        
        # Should have timezone buttons + nav row + back row
        assert len(kb) >= 3
        
        # Last row should be back button
        assert kb[-1][0]["callback_data"] == Action.SETTINGS

    def test_timezone_callback_no_slash(self):
        """Timezone callbacks should not contain slashes."""
        markup = markup_timezone_picker(page=0)
        for row in markup["inline_keyboard"]:
            for btn in row:
                if btn.get("callback_data", "").startswith(Action.SETTINGS_SET_TZ_PREFIX):
                    assert "/" not in btn["callback_data"]


class TestTimePicker:
    """Test time picker functionality."""

    def test_markup_time_picker_pagination(self):
        """Time picker should have proper pagination."""
        total_pages = (len(TIME_SLOTS) + 11) // 12  # page_size=12
        
        # Page 0 should have "next" but not "prev"
        page0 = markup_time_picker(page=0)
        nav_row = page0["inline_keyboard"][-2]  # Second to last row
        nav_texts = [btn["text"] for btn in nav_row]
        assert "➡️" in nav_texts
        
        # Middle page should have both
        if total_pages > 2:
            page1 = markup_time_picker(page=1)
            nav_row = page1["inline_keyboard"][-2]
            nav_texts = [btn["text"] for btn in nav_row]
            assert "⬅️" in nav_texts
            assert "➡️" in nav_texts

    def test_time_picker_time_format(self):
        """Time picker buttons should have valid time format."""
        markup = markup_time_picker(page=0)
        for row in markup["inline_keyboard"][:-2]:  # Skip nav and back rows
            for btn in row:
                if btn.get("callback_data", "").startswith(Action.SETTINGS_SET_TIME_PREFIX):
                    time_str = btn["text"]
                    assert ":" in time_str
                    h, m = time_str.split(":")
                    assert 0 <= int(h) <= 23
                    assert int(m) in (0, 30)


class TestInviteScreen:
    """Test invite screen rendering."""

    def test_format_invite_expires_future(self):
        """Should format future expiration correctly."""
        expires = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
        date_str, delta_str = format_invite_expires(expires, "UTC")
        
        assert "UTC" in date_str
        assert "ч" in delta_str
        assert "м" in delta_str

    def test_format_invite_expires_past(self):
        """Should show 'истекло' for past dates."""
        expires = datetime.now(timezone.utc) - timedelta(hours=1)
        date_str, delta_str = format_invite_expires(expires, "UTC")
        
        assert delta_str == "истекло"

    def test_screen_invite_has_link(self):
        """Invite screen should contain the invite link."""
        payload = screen_invite(
            chat_id=123,
            bot_username="TestBot",
            team_id="team123",
            team_name="Test Team",
            invite_token="abc123",
            invite_role="dev",
        )
        
        assert "https://t.me/TestBot?start=invite_team123_abc123" in payload["text"]
        assert "Разработчик" in payload["text"]


class TestActionRouting:
    """Test that action routing patterns work correctly."""

    def test_action_starts_with_check(self):
        """Test startswith checks for action routing."""
        # Simulate routing logic
        action = "menu:team:invite:show:qa"
        
        if action.startswith(Action.INVITE_SHOW_PREFIX):
            role = action[len(Action.INVITE_SHOW_PREFIX):]
            assert role == "qa"

    def test_action_exact_match(self):
        """Test exact match for simple actions."""
        action = Action.SETTINGS
        assert action == "menu:settings"

    def test_nested_action_parsing(self):
        """Test parsing of nested callback data."""
        action = "menu:settings:set_time:14:30"
        
        # Should match the set_time prefix
        assert action.startswith(Action.SETTINGS_SET_TIME_PREFIX)
        
        # Extract time (everything after prefix)
        time_str = action[len(Action.SETTINGS_SET_TIME_PREFIX):]
        assert time_str == "14:30"


class TestDeterministicTeamSelection:
    """Test deterministic team selection logic."""

    def test_sorted_teams(self):
        """Teams should be selected in sorted order."""
        teams = ["team_c", "team_a", "team_b"]
        sorted_teams = sorted(teams)
        
        assert sorted_teams[0] == "team_a"
        assert sorted_teams == ["team_a", "team_b", "team_c"]

    def test_first_team_always_same(self):
        """First team should always be the same regardless of input order."""
        teams1 = ["team_c", "team_a", "team_b"]
        teams2 = ["team_b", "team_c", "team_a"]
        teams3 = ["team_a", "team_b", "team_c"]
        
        first1 = sorted(teams1)[0]
        first2 = sorted(teams2)[0]
        first3 = sorted(teams3)[0]
        
        assert first1 == first2 == first3 == "team_a"


class TestBlockersScreen:
    """Test blockers screen rendering."""

    def test_screen_blockers_with_data(self):
        """Blockers screen should display blocker data correctly."""
        blockers = [
            ("user1", "Иван Иванов", "Сервер недоступен", "critical"),
            ("user2", "Петр Петров", "Нет доступа к БД", "high"),
            ("user3", "Мария Сидорова", "Мелкая проблема", "medium"),
        ]
        payload = screen_blockers(chat_id=123, blockers=blockers)
        
        assert "chat_id" in payload
        assert payload["chat_id"] == 123
        assert "text" in payload
        assert "reply_markup" in payload
        # New format: summary header with severity counts
        assert "Блокеры команды (3)" in payload["text"]
        assert "🔴" in payload["text"]  # critical count
        assert "🟠" in payload["text"]  # high count
        assert "Обновлено:" in payload["text"]  # timestamp for uniqueness
        # Buttons for each blocker
        kb = payload["reply_markup"]["inline_keyboard"]
        blocker_buttons = [btn for row in kb for btn in row if btn.get("callback_data", "").startswith("menu:digest:blocker:")]
        assert len(blocker_buttons) == 3  # 3 blockers = 3 buttons

    def test_screen_blockers_empty(self):
        """Empty blockers should show success message."""
        payload = screen_blockers(chat_id=123, blockers=[])
        
        assert "✅" in payload["text"]
        assert "Блокеров нет" in payload["text"]
        assert "Обновлено:" in payload["text"]  # timestamp for uniqueness

    def test_screen_blockers_has_refresh_button(self):
        """Blockers screen should have refresh button."""
        payload = screen_blockers(chat_id=123, blockers=[])
        kb = payload["reply_markup"]["inline_keyboard"]
        
        refresh_found = False
        for row in kb:
            for btn in row:
                if "Обновить" in btn.get("text", ""):
                    refresh_found = True
                    assert btn["callback_data"] == Action.DIGEST_BLOCKERS
        assert refresh_found

    def test_screen_blockers_unique_on_each_call(self):
        """Each call should produce unique text due to timestamp."""
        import time
        payload1 = screen_blockers(chat_id=123, blockers=[])
        time.sleep(0.01)  # Small delay to ensure different timestamp
        payload2 = screen_blockers(chat_id=123, blockers=[])
        
        # Text should be different due to milliseconds in timestamp
        assert payload1["text"] != payload2["text"]


class TestDigestMembersListScreen:
    """Test digest members list screen rendering."""

    def test_screen_members_list_renders(self):
        """Members list should render correctly."""
        members = [
            ("user1", "Иван Иванов", "✅", "TASK-1, TASK-2"),
            ("user2", "Мария Петрова", "🔴", "—"),
        ]
        payload = screen_digest_members_list(chat_id=123, members=members)
        
        assert "chat_id" in payload
        assert "text" in payload
        assert "Иван Иванов" in payload["text"]
        assert "Мария Петрова" in payload["text"]
        assert "Обновлено:" in payload["text"]  # timestamp

    def test_screen_members_list_has_buttons(self):
        """Members list should have buttons for each member."""
        members = [
            ("user1", "Иван Иванов", "✅", "TASK-1"),
            ("user2", "Мария Петрова", "🔴", "—"),
        ]
        payload = screen_digest_members_list(chat_id=123, members=members)
        kb = payload["reply_markup"]["inline_keyboard"]
        
        # Should have button for each member + back button
        assert len(kb) == len(members) + 1
        
        # Check member buttons don't have icon (cleaner UI)
        assert kb[0][0]["text"] == "Иван Иванов"
        assert kb[1][0]["text"] == "Мария Петрова"

    def test_screen_members_list_unique_on_each_call(self):
        """Each call should produce unique text."""
        import time
        members = [("user1", "Test User", "✅", "—")]
        payload1 = screen_digest_members_list(chat_id=123, members=members)
        time.sleep(0.01)
        payload2 = screen_digest_members_list(chat_id=123, members=members)
        
        assert payload1["text"] != payload2["text"]


class TestDigestMemberCardScreen:
    """Test member card screen rendering."""

    def test_screen_member_card_with_data(self):
        """Member card should display all data correctly."""
        payload = screen_digest_member_card(
            chat_id=123,
            user_id="user1",
            display_name="Иван Иванов",
            tasks_yesterday=["Завершил TASK-1", "Код-ревью TASK-2"],
            tasks_today=["Начну TASK-3"],
            blockers=[("Нет доступа к серверу", "critical")],
            is_overdue=False,
        )
        
        assert "Иван Иванов" in payload["text"]
        assert "🟢" in payload["text"]  # not overdue
        assert "TASK-1" in payload["text"]
        assert "TASK-3" in payload["text"]
        assert "🚧" in payload["text"]  # blockers section
        assert "Обновлено:" in payload["text"]

    def test_screen_member_card_overdue(self):
        """Overdue member should show red indicator."""
        payload = screen_digest_member_card(
            chat_id=123,
            user_id="user1",
            display_name="Иван Иванов",
            tasks_yesterday=[],
            tasks_today=[],
            blockers=[],
            is_overdue=True,
        )
        
        assert "🔴" in payload["text"]
        # Should have remind button for overdue member
        kb = payload["reply_markup"]["inline_keyboard"]
        remind_found = any("Напомнить" in btn.get("text", "") for row in kb for btn in row)
        assert remind_found

    def test_screen_member_card_unique_on_each_call(self):
        """Each call should produce unique text."""
        import time
        payload1 = screen_digest_member_card(
            chat_id=123, user_id="u1", display_name="Test",
            tasks_yesterday=[], tasks_today=[], blockers=[], is_overdue=False
        )
        time.sleep(0.01)
        payload2 = screen_digest_member_card(
            chat_id=123, user_id="u1", display_name="Test",
            tasks_yesterday=[], tasks_today=[], blockers=[], is_overdue=False
        )
        
        assert payload1["text"] != payload2["text"]


class TestRisksScreen:
    """Test risks screen rendering."""

    def test_screen_risks_with_data(self):
        """Risks screen should display risk data."""
        payload = screen_risks(
            chat_id=123,
            no_report_count=2,
            stuck_blockers=3,
        )
        
        assert "Топ рисков" in payload["text"]
        assert "Нет отчёта" in payload["text"]
        assert "Обновлено:" in payload["text"]

    def test_screen_risks_no_risks(self):
        """No risks should show success message."""
        payload = screen_risks(chat_id=123)
        
        assert "✅" in payload["text"]
        assert "Активных рисков не обнаружено" in payload["text"]

    def test_screen_risks_unique_on_each_call(self):
        """Each call should produce unique text."""
        import time
        payload1 = screen_risks(chat_id=123, no_report_count=1)
        time.sleep(0.01)
        payload2 = screen_risks(chat_id=123, no_report_count=1)
        
        assert payload1["text"] != payload2["text"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
