"""Jira Handlers - Jira integration, account linking, setup wizard."""
from __future__ import annotations

from typing import Dict, Optional

from src.integrations.telegram.handlers.base import BaseHandler
from src.integrations.telegram.screens import (
    screen_error,
    screen_jira_board_select,
    screen_jira_link,
    screen_jira_project_select,
    screen_jira_setup_complete,
    screen_jira_setup_prompt,
    screen_jira_team_settings,
    screen_jira_user_select,
    screen_message,
)


class JiraHandlers(BaseHandler):
    """Handlers for Jira integration operations."""
    
    # ========================================================================
    # Team Jira Settings
    # ========================================================================
    def build_jira_team_settings(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build Jira team settings screen."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        if not self.jira_service:
            return self._error_response(chat_id, "Jira интеграция не настроена.", message_id)
        
        jira_cfg = self.jira_service.get_team_config(team_id)
        
        return self._with_message_id(
            screen_jira_team_settings(
                chat_id=chat_id,
                jira_connected=jira_cfg is not None,
                base_url=jira_cfg.base_url if jira_cfg else None,
                project_key=jira_cfg.project_key if jira_cfg else None,
            ),
            message_id
        )

    # ========================================================================
    # User Jira Linking
    # ========================================================================
    def build_jira_link_screen(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build Jira account link screen."""
        team_id = self._get_active_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет команды.", message_id)
        
        if not self.jira_service:
            return self._error_response(chat_id, "Jira интеграция не настроена.", message_id)
        
        jira_cfg = self.jira_service.get_team_config(team_id)
        if not jira_cfg:
            return self._error_response(chat_id, "Jira не подключена к команде.", message_id)
        
        cfg = self.schedule_service.get_team_config(team_id)
        member = next((m for m in cfg.members if m.user_id == user_id), None)
        
        is_linked = bool(member and member.jira_account_id)
        jira_name = member.jira_display_name if member else None
        
        # Set state to await email input if not linked
        if not is_linked:
            self._set_state(user_id, "await_jira_email")
        
        return self._with_message_id(
            screen_jira_link(chat_id, jira_linked=is_linked, jira_display_name=jira_name),
            message_id
        )

    def build_jira_link_prompt(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Show prompt to enter Jira email for linking."""
        self._set_state(user_id, "await_jira_email")
        return self._with_message_id(
            screen_message(chat_id, "📧 Введите ваш email в Jira:"),
            message_id
        )

    def handle_jira_email_input(self, chat_id: int, user_id: str, text: str) -> Dict:
        """Handle Jira email input for account linking."""
        self._clear_state(user_id)
        team_id = self._get_active_team(user_id)
        
        if not team_id or not self.jira_service:
            return self._error_response(chat_id, "Ошибка: нет команды или Jira.")
        
        email = text.strip()
        
        # Search for Jira users
        users = self.jira_service.search_jira_users(team_id, email)
        
        if not users:
            return self._error_response(chat_id, f"Пользователь с email '{email}' не найден в Jira.")
        
        if len(users) == 1:
            # Auto-link if single match
            user = users[0]
            success = self.jira_service.link_user_jira(team_id, user_id, user.account_id, user.display_name, email)
            if success:
                return screen_message(chat_id, f"✅ Аккаунт Jira привязан: {email}")
            else:
                return self._error_response(chat_id, "Не удалось привязать аккаунт.")
        
        # Multiple matches - show selection
        return screen_jira_user_select(chat_id, users)

    def handle_jira_select_user(self, chat_id: int, user_id: str, account_id: str, message_id: Optional[int] = None) -> Dict:
        """Handle Jira user selection."""
        team_id = self._get_active_team(user_id)
        
        if not team_id or not self.jira_service:
            return self._error_response(chat_id, "Ошибка.", message_id)
        
        # Get user details
        jira_user = self.jira_service.get_jira_user(team_id, account_id)
        if not jira_user:
            return self._error_response(chat_id, "Пользователь не найден.", message_id)
        
        # Get email from jira_user if available
        user_email = jira_user.email if jira_user.email else None
        success = self.jira_service.link_user_jira(team_id, user_id, account_id, jira_user.display_name, user_email)
        
        if success:
            display = user_email or jira_user.display_name
            return screen_message(chat_id, f"✅ Аккаунт Jira привязан: {display}")
        else:
            return self._error_response(chat_id, "Не удалось привязать аккаунт.", message_id)

    def handle_jira_unlink(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Handle Jira account unlink."""
        team_id = self._get_active_team(user_id)
        
        if not team_id or not self.jira_service:
            return self._error_response(chat_id, "Ошибка.", message_id)
        
        success = self.jira_service.unlink_user_jira(team_id, user_id)
        
        if success:
            return self.build_jira_link_screen(chat_id, user_id, message_id)
        else:
            return self._error_response(chat_id, "Не удалось отвязать аккаунт.", message_id)

    # ========================================================================
    # Jira Setup Wizard (for teamlead)
    # ========================================================================
    def build_jira_setup_prompt(self, chat_id: int, user_id: str, step: str, message_id: Optional[int] = None) -> Dict:
        """Show Jira setup wizard step."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        if step == "url":
            self._set_state(user_id, "jira_setup_url")
            self._jira_setup[user_id] = {"team_id": team_id}
            return self._with_message_id(
                screen_jira_setup_prompt(chat_id, step="url"),
                message_id
            )
        
        return self._error_response(chat_id, "Неизвестный шаг.", message_id)

    def handle_jira_setup_input(self, chat_id: int, user_id: str, text: str, state: str) -> Dict:
        """Handle Jira setup wizard input."""
        setup = self._jira_setup.get(user_id, {})
        team_id = setup.get("team_id")
        
        if not team_id:
            self._clear_state(user_id)
            return self._error_response(chat_id, "Сессия настройки истекла.")
        
        if state == "jira_setup_url":
            # Validate and save URL
            url = text.strip().rstrip("/")
            if not url.startswith("http"):
                return self._error_response(chat_id, "URL должен начинаться с http:// или https://")
            
            setup["base_url"] = url
            self._jira_setup[user_id] = setup
            self._set_state(user_id, "jira_setup_email")
            return screen_message(chat_id, "📧 Введите email администратора Jira:")
        
        if state == "jira_setup_email":
            setup["email"] = text.strip()
            self._jira_setup[user_id] = setup
            self._set_state(user_id, "jira_setup_token")
            return screen_message(chat_id, "🔑 Введите API токен Jira:")
        
        if state == "jira_setup_token":
            setup["token"] = text.strip()
            self._jira_setup[user_id] = setup
            
            # Validate credentials
            if self.jira_service:
                valid = self.jira_service.validate_credentials(
                    setup["base_url"], setup["email"], setup["token"]
                )
                if not valid:
                    return self._error_response(chat_id, "❌ Неверные учётные данные Jira.")
                
                # Get projects for selection
                # Temporarily save config to get projects
                self.jira_service.save_team_config(
                    team_id, setup["base_url"], setup["email"], setup["token"], ""
                )
                projects = self.jira_service.get_projects(team_id)
                
                if projects:
                    self._set_state(user_id, "jira_setup_project")
                    return screen_jira_project_select(chat_id, projects)
                else:
                    return self._error_response(chat_id, "Не найдено проектов в Jira.")
            
            return self._error_response(chat_id, "Jira сервис недоступен.")
        
        self._clear_state(user_id)
        return self._error_response(chat_id, "Неизвестный шаг настройки.")

    def handle_jira_select_project(self, chat_id: int, user_id: str, project_key: str, message_id: Optional[int] = None) -> Dict:
        """Handle Jira project selection."""
        setup = self._jira_setup.get(user_id, {})
        team_id = setup.get("team_id")
        
        if not team_id or not self.jira_service:
            return self._error_response(chat_id, "Сессия истекла.", message_id)
        
        setup["project_key"] = project_key
        self._jira_setup[user_id] = setup
        
        # Update config with project
        self.jira_service.save_team_config(
            team_id, setup["base_url"], setup["email"], setup["token"], project_key
        )
        
        # Get boards for selection
        boards = self.jira_service.get_boards(team_id, project_key)
        
        if boards:
            self._set_state(user_id, "jira_setup_board")
            return self._with_message_id(screen_jira_board_select(chat_id, boards), message_id)
        
        # No boards - complete setup
        self._clear_state(user_id)
        self._jira_setup.pop(user_id, None)
        return self._with_message_id(
            screen_jira_setup_complete(chat_id, project_key, None),
            message_id
        )

    def handle_jira_select_board(self, chat_id: int, user_id: str, board_id: int, message_id: Optional[int] = None) -> Dict:
        """Handle Jira board selection."""
        setup = self._jira_setup.get(user_id, {})
        team_id = setup.get("team_id")
        project_key = setup.get("project_key")
        
        if not team_id or not self.jira_service:
            return self._error_response(chat_id, "Сессия истекла.", message_id)
        
        # Update config with board
        self.jira_service.save_team_config(
            team_id, setup["base_url"], setup["email"], setup["token"], project_key, board_id
        )
        
        self._clear_state(user_id)
        self._jira_setup.pop(user_id, None)
        
        return self._with_message_id(
            screen_jira_setup_complete(chat_id, project_key, board_id),
            message_id
        )

    def handle_jira_disconnect(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Handle Jira disconnect for team."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        if not self.jira_service:
            return self._error_response(chat_id, "Jira сервис недоступен.", message_id)
        
        success = self.jira_service.disconnect_team(team_id)
        
        if success:
            return screen_message(chat_id, "✅ Jira отключена от команды.")
        else:
            return self._error_response(chat_id, "Не удалось отключить Jira.", message_id)

    # ========================================================================
    # Jira Link for Member (by teamlead)
    # ========================================================================
    def build_jira_link_member_prompt(self, chat_id: int, user_id: str, member_id: str, message_id: Optional[int] = None) -> Dict:
        """Show prompt to link Jira for a team member."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        self._set_state(user_id, "await_jira_email_for_member")
        self._jira_setup[user_id] = {"member_id": member_id, "team_id": team_id}
        
        return self._with_message_id(
            screen_message(chat_id, f"📧 Введите email участника в Jira:"),
            message_id
        )

    def handle_jira_email_for_member(self, chat_id: int, user_id: str, text: str) -> Dict:
        """Handle Jira email input for member linking."""
        setup = self._jira_setup.get(user_id, {})
        member_id = setup.get("member_id")
        team_id = setup.get("team_id")
        
        self._clear_state(user_id)
        self._jira_setup.pop(user_id, None)
        
        if not member_id or not team_id or not self.jira_service:
            return self._error_response(chat_id, "Ошибка сессии.")
        
        email = text.strip()
        users = self.jira_service.search_jira_users(team_id, email)
        
        if not users:
            return self._error_response(chat_id, f"Пользователь '{email}' не найден в Jira.")
        
        # Link first match
        jira_user = users[0]
        success = self.jira_service.link_user_jira(team_id, member_id, jira_user.account_id, jira_user.display_name)
        
        if success:
            return screen_message(chat_id, f"✅ Jira привязана для участника: {jira_user.display_name}")
        else:
            return self._error_response(chat_id, "Не удалось привязать Jira.")


__all__ = ["JiraHandlers"]
