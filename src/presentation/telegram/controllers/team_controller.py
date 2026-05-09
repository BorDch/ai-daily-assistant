"""Team Controller - Handles team management operations."""
from __future__ import annotations

from typing import Optional

from src.presentation.telegram.controllers.base import BaseController, Response, Context
from src.application.use_cases.team.manage_members import (
    AddMemberRequest,
    RemoveMemberRequest,
    ChangeMemberRoleRequest,
)
from src.application.use_cases.team.create_invite import CreateInviteRequest


class TeamController(BaseController):
    """Controller for team management operations.
    
    Follows Single Responsibility: only handles team-related actions.
    """
    
    def __init__(self, container, state_manager):
        super().__init__(container)
        self.state_manager = state_manager
    
    def handle_team_menu(self, ctx: Context) -> Response:
        """Show team management menu."""
        team_id = self.state_manager.get_active_team(ctx.user_id)
        if not team_id:
            return self._error(ctx.chat_id, "Вы не в команде", ctx.message_id)
        
        team = self.container.team_repository.get_by_id(team_id)
        if not team:
            return self._error(ctx.chat_id, "Команда не найдена", ctx.message_id)
        
        member = team.get_member(ctx.user_id)
        if not member or not member.is_teamlead:
            return self._error(ctx.chat_id, "Доступно только тимлидам", ctx.message_id)
        
        lines = [
            f"👥 Команда: {team.name}\n",
            f"Участников: {len(team.members)}",
            f"Время опроса: {team.daily_time}",
            f"Таймзона: {team.timezone}",
        ]
        
        kb = {
            "inline_keyboard": [
                [
                    {"text": "👥 Состав", "callback_data": "team:members"},
                    {"text": "📊 Статистика", "callback_data": "team:stats"},
                ],
                [{"text": "🔗 Инвайт-ссылка", "callback_data": "team:invite:dev"}],
                [{"text": "📨 Запросить отчёты", "callback_data": "team:request"}],
                [{"text": "⬅️ Назад", "callback_data": "menu:root"}],
            ]
        }
        
        return self._response(
            chat_id=ctx.chat_id,
            text="\n".join(lines),
            reply_markup=kb,
            message_id=ctx.message_id,
        )
    
    def handle_members_list(self, ctx: Context) -> Response:
        """Show team members list."""
        team_id = self.state_manager.get_active_team(ctx.user_id)
        team = self.container.team_repository.get_by_id(team_id) if team_id else None
        
        if not team:
            return self._error(ctx.chat_id, "Команда не найдена", ctx.message_id)
        
        lines = ["👥 Состав команды:\n"]
        kb_rows = []
        
        for m in team.members:
            name = m.get_display_name()
            role = m.role.value
            daily = "✅" if m.should_report else "❌"
            lines.append(f"• {name} — {role}, daily: {daily}")
            
            kb_rows.append([{
                "text": f"👤 {name[:20]}",
                "callback_data": f"team:member:{m.user_id}",
            }])
        
        kb_rows.append([{"text": "⬅️ Назад", "callback_data": "menu:team"}])
        
        return self._response(
            chat_id=ctx.chat_id,
            text="\n".join(lines),
            reply_markup={"inline_keyboard": kb_rows},
            message_id=ctx.message_id,
        )
    
    def handle_member_details(self, ctx: Context, member_id: str) -> Response:
        """Show member details."""
        team_id = self.state_manager.get_active_team(ctx.user_id)
        team = self.container.team_repository.get_by_id(team_id) if team_id else None
        
        if not team:
            return self._error(ctx.chat_id, "Команда не найдена", ctx.message_id)
        
        member = team.get_member(member_id)
        if not member:
            return self._error(ctx.chat_id, "Участник не найден", ctx.message_id)
        
        lines = [
            f"👤 Участник: {member.get_display_name()}\n",
            f"🆔 ID: {member.user_id}",
            f"🎭 Роль: {member.role.value}",
            f"📊 Участие: {'да' if member.should_report else 'нет'}",
        ]
        
        if member.jira_account_id:
            lines.append(f"🔗 Jira: ✅ {member.jira_display_name or 'привязан'}")
        
        kb_rows = [
            [{"text": "✏️ Изменить имя", "callback_data": f"member:name:{member_id}"}],
        ]
        
        if not member.is_teamlead:
            kb_rows.append([{"text": "🎭 Изменить роль", "callback_data": f"member:role:{member_id}"}])
        
        kb_rows.append([{"text": "⬅️ Назад", "callback_data": "team:members"}])
        
        return self._response(
            chat_id=ctx.chat_id,
            text="\n".join(lines),
            reply_markup={"inline_keyboard": kb_rows},
            message_id=ctx.message_id,
        )
    
    def handle_change_role(self, ctx: Context, member_id: str, new_role: str) -> Response:
        """Change member's role."""
        team_id = self.state_manager.get_active_team(ctx.user_id)
        
        request = ChangeMemberRoleRequest(
            team_id=team_id,
            user_id=member_id,
            new_role=new_role,
            requester_id=ctx.user_id,
        )
        
        result = self.container.manage_members_use_case.change_role(request)
        
        if result.success:
            return self.handle_member_details(ctx, member_id)
        else:
            return self._error(ctx.chat_id, result.error or "Ошибка", ctx.message_id)
    
    def handle_leave_team(self, ctx: Context) -> Response:
        """Handle user leaving team."""
        team_id = self.state_manager.get_active_team(ctx.user_id)
        
        request = RemoveMemberRequest(
            team_id=team_id,
            user_id=ctx.user_id,
            requester_id=ctx.user_id,
        )
        
        result = self.container.manage_members_use_case.remove_member(request)
        
        if result.success:
            self.state_manager.clear_active_team(ctx.user_id)
            return self._success(ctx.chat_id, "Вы вышли из команды")
        else:
            return self._error(ctx.chat_id, result.error or "Не удалось выйти", ctx.message_id)
    
    def handle_create_invite(self, ctx: Context, role: str = "dev") -> Response:
        """Create or get invite link."""
        team_id = self.state_manager.get_active_team(ctx.user_id)
        
        request = CreateInviteRequest(
            team_id=team_id,
            created_by=ctx.user_id,
            role=role,
        )
        
        result = self.container.create_invite_use_case.get_or_create(request)
        
        if not result.success:
            return self._error(ctx.chat_id, result.error or "Ошибка", ctx.message_id)
        
        lines = [
            f"🔗 Инвайт-ссылка ({role}):\n",
            result.invite_link,
            "",
            "Отправьте эту ссылку новому участнику.",
        ]
        
        kb = {
            "inline_keyboard": [
                [{"text": "➕ Новая ссылка", "callback_data": f"invite:new:{role}"}],
                [
                    {"text": "🔁 Для QA", "callback_data": "invite:show:qa"},
                    {"text": "🔁 Для Dev", "callback_data": "invite:show:dev"},
                ],
                [{"text": "⬅️ Назад", "callback_data": "menu:team"}],
            ]
        }
        
        return self._response(
            chat_id=ctx.chat_id,
            text="\n".join(lines),
            reply_markup=kb,
            message_id=ctx.message_id,
        )


__all__ = ["TeamController"]
