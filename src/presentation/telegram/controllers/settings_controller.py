"""Settings Controller - Handles user and team settings."""
from __future__ import annotations

from typing import Optional

from src.presentation.telegram.controllers.base import BaseController, Response, Context


class SettingsController(BaseController):
    """Controller for settings operations.
    
    Follows Single Responsibility: only handles settings-related actions.
    """
    
    def __init__(self, container, state_manager):
        super().__init__(container)
        self.state_manager = state_manager
    
    def handle_settings_menu(self, ctx: Context) -> Response:
        """Show settings menu."""
        team_id = self.state_manager.get_active_team(ctx.user_id)
        if not team_id:
            return self._error(ctx.chat_id, "Вы не в команде", ctx.message_id)
        
        team = self.container.team_repository.get_by_id(team_id)
        if not team:
            return self._error(ctx.chat_id, "Команда не найдена", ctx.message_id)
        
        member = team.get_member(ctx.user_id)
        if not member:
            return self._error(ctx.chat_id, "Вы не участник команды", ctx.message_id)
        
        is_teamlead = member.is_teamlead
        display_name = member.get_display_name()
        
        lines = [
            "⚙️ Настройки\n",
            f"👤 Имя: {display_name}",
            f"📊 Участие в опросах: {'да' if member.should_report else 'нет'}",
        ]
        
        if is_teamlead:
            lines.extend([
                f"⏰ Время опроса: {team.daily_time}",
                f"🌍 Таймзона: {team.timezone}",
            ])
        
        kb_rows = []
        
        # Time/timezone only for teamlead
        if is_teamlead:
            kb_rows.append([
                {"text": "⏰ Время опроса", "callback_data": "settings:time"},
                {"text": "🌍 Таймзона", "callback_data": "settings:tz"},
            ])
        
        kb_rows.append([
            {"text": "✅ Участвовать", "callback_data": "settings:on"},
            {"text": "🚫 Не участвовать", "callback_data": "settings:off"},
        ])
        
        kb_rows.append([{"text": "✏️ Изменить имя", "callback_data": "settings:name"}])
        kb_rows.append([{"text": "⬅️ Назад", "callback_data": "menu:root"}])
        
        return self._response(
            chat_id=ctx.chat_id,
            text="\n".join(lines),
            reply_markup={"inline_keyboard": kb_rows},
            message_id=ctx.message_id,
        )
    
    def handle_toggle_participation(self, ctx: Context, should_report: bool) -> Response:
        """Toggle daily participation."""
        team_id = self.state_manager.get_active_team(ctx.user_id)
        
        result = self.container.manage_members_use_case.toggle_participation(
            team_id=team_id,
            user_id=ctx.user_id,
            should_report=should_report,
        )
        
        if result.success:
            return self.handle_settings_menu(ctx)
        else:
            return self._error(ctx.chat_id, result.error or "Ошибка", ctx.message_id)
    
    def handle_set_display_name(self, ctx: Context, name: str) -> Response:
        """Set user's display name."""
        team_id = self.state_manager.get_active_team(ctx.user_id)
        
        result = self.container.manage_members_use_case.set_display_name(
            team_id=team_id,
            user_id=ctx.user_id,
            display_name=name,
        )
        
        if result.success:
            return self._success(ctx.chat_id, f"Имя изменено на: {name}")
        else:
            return self._error(ctx.chat_id, result.error or "Ошибка", ctx.message_id)
    
    def handle_set_time(self, ctx: Context, time_str: str) -> Response:
        """Set daily poll time (teamlead only)."""
        team_id = self.state_manager.get_active_team(ctx.user_id)
        team = self.container.team_repository.get_by_id(team_id) if team_id else None
        
        if not team:
            return self._error(ctx.chat_id, "Команда не найдена", ctx.message_id)
        
        member = team.get_member(ctx.user_id)
        if not member or not member.is_teamlead:
            return self._error(ctx.chat_id, "Доступно только тимлидам", ctx.message_id)
        
        team.set_daily_time(time_str)
        self.container.team_repository.save(team)
        
        return self.handle_settings_menu(ctx)
    
    def handle_set_timezone(self, ctx: Context, timezone: str) -> Response:
        """Set team timezone (teamlead only)."""
        team_id = self.state_manager.get_active_team(ctx.user_id)
        team = self.container.team_repository.get_by_id(team_id) if team_id else None
        
        if not team:
            return self._error(ctx.chat_id, "Команда не найдена", ctx.message_id)
        
        member = team.get_member(ctx.user_id)
        if not member or not member.is_teamlead:
            return self._error(ctx.chat_id, "Доступно только тимлидам", ctx.message_id)
        
        team.set_timezone(timezone)
        self.container.team_repository.save(team)
        
        return self.handle_settings_menu(ctx)


__all__ = ["SettingsController"]
