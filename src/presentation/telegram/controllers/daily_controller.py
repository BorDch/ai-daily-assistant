"""Daily Report Controller - Handles daily report submission flow."""
from __future__ import annotations

from typing import Dict, Optional

from src.presentation.telegram.controllers.base import BaseController, Response, Context
from src.application.use_cases.daily.submit_report import SubmitReportRequest
from src.application.use_cases.daily.match_tasks import MatchTasksRequest


class DailyController(BaseController):
    """Controller for daily report operations.
    
    Follows Single Responsibility: only handles daily report flow.
    Follows Dependency Inversion: depends on use cases, not concrete services.
    """
    
    def __init__(self, container, state_manager):
        super().__init__(container)
        self.state_manager = state_manager
    
    def handle_daily_start(self, ctx: Context) -> Response:
        """Start daily report flow - show prompt."""
        self.state_manager.set_awaiting_daily(ctx.user_id)
        
        return self._response(
            chat_id=ctx.chat_id,
            text="📝 Заполните daily-отчёт.\n\nФормат:\nВчера: что делал\nСегодня: что планирую\nБлокеры: проблемы (или 'нет')",
            message_id=ctx.message_id,
        )
    
    def handle_daily_input(self, ctx: Context) -> Response:
        """Handle daily report text input."""
        if not ctx.text:
            return self._error(ctx.chat_id, "Пустой отчёт")
        
        team_id = self.state_manager.get_active_team(ctx.user_id)
        if not team_id:
            return self._error(ctx.chat_id, "Вы не в команде")
        
        # Submit report (preview mode - skip Jira for now)
        request = SubmitReportRequest(
            user_id=ctx.user_id,
            team_id=team_id,
            raw_text=ctx.text,
            skip_jira=True,  # First pass - just parse
        )
        
        result = self.container.submit_report_use_case.execute(request)
        
        if not result.success:
            return self._error(ctx.chat_id, result.error or "Ошибка обработки")
        
        # Store draft for confirmation
        self.state_manager.set_pending_report(ctx.user_id, {
            "raw": ctx.text,
            "report": result.report,
            "team_id": team_id,
        })
        
        # Build preview
        report = result.report
        lines = [
            "📋 Предпросмотр отчёта:\n",
            f"Парсинг: {report.parse_status.value} ({report.confidence})",
            f"Вчера: {len(report.tasks_yesterday)} задач",
            f"Сегодня: {len(report.tasks_today)} задач",
            f"Блокеры: {len(report.blockers)}",
        ]
        
        # Show tasks
        if report.all_tasks:
            lines.append("\nЗадачи:")
            for t in report.all_tasks[:5]:
                lines.append(f"  • {t.title[:50]}")
        
        kb = {
            "inline_keyboard": [
                [
                    {"text": "✅ Подтвердить", "callback_data": "confirm"},
                    {"text": "✏️ Редактировать", "callback_data": "edit"},
                ],
            ]
        }
        
        return self._response(
            chat_id=ctx.chat_id,
            text="\n".join(lines),
            reply_markup=kb,
        )
    
    def handle_confirm(self, ctx: Context) -> Response:
        """Confirm and submit daily report."""
        draft = self.state_manager.get_pending_report(ctx.user_id)
        if not draft:
            return self._error(ctx.chat_id, "Нет отчёта для отправки")
        
        team_id = draft.get("team_id")
        
        # Check if Jira matching is needed
        if self.container.match_tasks_use_case and draft.get("report"):
            report = draft["report"]
            task_texts = [t.title for t in report.all_tasks]
            
            if task_texts:
                # Get member's Jira account
                team = self.container.team_repository.get_by_id(team_id)
                member = team.get_member(ctx.user_id) if team else None
                jira_account_id = member.jira_account_id if member else None
                
                match_request = MatchTasksRequest(
                    team_id=team_id,
                    user_id=ctx.user_id,
                    tasks=task_texts,
                    jira_account_id=jira_account_id,
                    board_id=team.jira_board_id if team else None,
                )
                
                match_result = self.container.match_tasks_use_case.execute(match_request)
                
                if match_result.needs_confirmation:
                    # Store matches and show confirmation UI
                    self.state_manager.set_jira_matches(ctx.user_id, match_result.matches)
                    return self._show_next_confirmation(ctx)
        
        # No Jira or no confirmations needed - finalize
        return self._finalize_report(ctx, draft)
    
    def _finalize_report(self, ctx: Context, draft: Dict) -> Response:
        """Finalize and save the report."""
        request = SubmitReportRequest(
            user_id=ctx.user_id,
            team_id=draft.get("team_id", ""),
            raw_text=draft.get("raw", ""),
            skip_jira=False,
        )
        
        result = self.container.submit_report_use_case.execute(request)
        
        # Clear state
        self.state_manager.clear_pending_report(ctx.user_id)
        self.state_manager.clear_jira_matches(ctx.user_id)
        
        if result.success:
            return self._success(ctx.chat_id, result.message, ctx.message_id)
        else:
            return self._error(ctx.chat_id, result.error or "Ошибка сохранения")
    
    def _show_next_confirmation(self, ctx: Context) -> Response:
        """Show next Jira task confirmation screen."""
        matches = self.state_manager.get_jira_matches(ctx.user_id)
        if not matches:
            draft = self.state_manager.get_pending_report(ctx.user_id)
            return self._finalize_report(ctx, draft or {})
        
        # Find next match needing confirmation
        for idx, match in enumerate(matches):
            if match.needs_confirmation:
                return self._build_confirmation_screen(ctx, idx, match)
        
        # All confirmed - finalize
        draft = self.state_manager.get_pending_report(ctx.user_id)
        return self._finalize_report(ctx, draft or {})
    
    def _build_confirmation_screen(self, ctx: Context, idx: int, match) -> Response:
        """Build Jira task confirmation screen."""
        lines = [
            "🔗 Сопоставление с Jira\n",
            f"📝 Текст: {match.report_text[:80]}",
        ]
        
        kb_rows = []
        
        if match.matched_key:
            lines.extend([
                "",
                f"🎯 Найдена задача: {match.matched_key}",
                f"   Уверенность: {match.confidence}",
                "",
                "Это правильная задача?",
            ])
            kb_rows.append([
                {"text": "✅ Да", "callback_data": f"jira_confirm:{idx}:{match.matched_key}"},
                {"text": "❌ Нет", "callback_data": f"jira_reject:{idx}"},
            ])
        
        # Add candidates
        if match.candidates:
            for c in match.candidates[:4]:
                if not match.matched_key or str(c.key) != str(match.matched_key):
                    kb_rows.append([{
                        "text": f"{c.key}: {c.summary[:35]}...",
                        "callback_data": f"jira_select:{idx}:{c.key}",
                    }])
        
        kb_rows.append([{"text": "⏭ Пропустить", "callback_data": f"jira_reject:{idx}"}])
        
        return self._response(
            chat_id=ctx.chat_id,
            text="\n".join(lines),
            reply_markup={"inline_keyboard": kb_rows},
            message_id=ctx.message_id,
        )
    
    def handle_jira_confirm(self, ctx: Context, idx: int, issue_key: str) -> Response:
        """Handle user confirming a Jira match."""
        matches = self.state_manager.get_jira_matches(ctx.user_id)
        if idx < len(matches):
            matches[idx].needs_confirmation = False
            matches[idx].matched_key = issue_key
        
        return self._show_next_confirmation(ctx)
    
    def handle_jira_reject(self, ctx: Context, idx: int) -> Response:
        """Handle user rejecting a Jira match."""
        matches = self.state_manager.get_jira_matches(ctx.user_id)
        if idx < len(matches):
            matches[idx].needs_confirmation = False
            matches[idx].matched_key = None
        
        return self._show_next_confirmation(ctx)
    
    def handle_edit(self, ctx: Context) -> Response:
        """Allow user to re-enter daily report."""
        self.state_manager.clear_pending_report(ctx.user_id)
        return self.handle_daily_start(ctx)


__all__ = ["DailyController"]
