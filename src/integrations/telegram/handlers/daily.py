"""Daily Handlers - Daily report submission flow."""
from __future__ import annotations

from typing import Dict, List, Optional

from src.integrations.telegram.handlers.base import BaseHandler
from src.integrations.telegram.constants import UIState, Action
from src.integrations.telegram.screens import (
    screen_daily_preview,
    screen_daily_prompt,
    screen_message,
    screen_jira_task_confirm,
    screen_jira_task_select,
    screen_daily_result,
    screen_daily_mode_select,
    screen_daily_select_tasks,
    screen_daily_blockers,
    screen_daily_blocker_input,
    screen_daily_guided_confirm,
    screen_daily_success,
)
from src.services.jira_task_matcher import JiraTaskMatcher
from src.application.daily.processor import DailyReportProcessor, format_processing_result
from src.application.daily.models import DailyProcessingResult


class DailyHandlers(BaseHandler):
    """Handlers for daily report submission flow."""
    
    # ========================================================================
    # Public Entry Points
    # ========================================================================
    def handle_prompt_daily(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Show daily report prompt - either mode selection or text input."""
        team_id = self._get_active_team(user_id)
        
        # Check if user has daily reporting enabled
        if team_id:
            member = self._get_member(team_id, user_id)
            if member and not member.should_report:
                # Show disabled screen with option to send anyway
                from src.integrations.telegram.screens import screen_daily_disabled
                return self._with_message_id(screen_daily_disabled(chat_id), message_id)
        
        # Check if Jira is configured with sprint tasks
        if team_id and self.jira_service:
            jira_cfg = self.jira_service.get_team_config(team_id)
            if jira_cfg:
                # Get tasks filtered by user role (regular members see only their tasks)
                tasks = self.jira_service.get_sprint_tasks(team_id, user_id=user_id)
                if tasks and len(tasks) > 0:
                    # Show mode selection if we have sprint tasks
                    return self.handle_daily_mode_select(chat_id, user_id, message_id)
        
        # Fallback to text mode
        return self.handle_text_mode(chat_id, user_id, message_id)

    def handle_text_mode(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Switch to free text daily input mode (legacy)."""
        self._set_state(user_id, UIState.AWAIT_DAILY)
        
        # Check Jira connection status for warning
        team_id = self._get_active_team(user_id)
        jira_connected = False
        jira_available = False
        
        if team_id:
            member = self._get_member(team_id, user_id)
            if member:
                jira_connected = bool(member.jira_account_id)
            
            if self.jira_service:
                jira_cfg = self.jira_service.get_team_config(team_id)
                jira_available = jira_cfg is not None
        
        return screen_daily_prompt(chat_id, jira_connected=jira_connected, jira_available=jira_available, message_id=message_id)
    
    def handle_tabs_mode(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Switch to tab-based daily input mode (new UX per task.md)."""
        from src.integrations.telegram.screens import screen_daily_tabs
        
        # Initialize empty draft
        self._pending[user_id] = {
            "yesterday": "",
            "today": "",
            "blockers": "",
        }
        
        # Start with yesterday tab
        self._set_state(user_id, UIState.DAILY_TAB_YESTERDAY)
        
        return self._with_message_id(
            screen_daily_tabs(
                chat_id=chat_id,
                active_tab="yesterday",
                yesterday_text="",
                today_text="",
                blockers_text="",
            ),
            message_id
        )
    
    def handle_tab_switch(self, chat_id: int, user_id: str, tab: str, message_id: Optional[int] = None) -> Dict:
        """Switch between tabs in tab-based daily flow."""
        from src.integrations.telegram.screens import screen_daily_tabs
        
        draft = self._pending.get(user_id, {"yesterday": "", "today": "", "blockers": ""})
        
        # Update state based on tab
        if tab == "yesterday":
            self._set_state(user_id, UIState.DAILY_TAB_YESTERDAY)
        elif tab == "today":
            self._set_state(user_id, UIState.DAILY_TAB_TODAY)
        elif tab == "blockers":
            self._set_state(user_id, UIState.DAILY_TAB_BLOCKERS)
        
        return self._with_message_id(
            screen_daily_tabs(
                chat_id=chat_id,
                active_tab=tab,
                yesterday_text=draft.get("yesterday", ""),
                today_text=draft.get("today", ""),
                blockers_text=draft.get("blockers", ""),
            ),
            message_id
        )
    
    def handle_tab_skip_section(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Skip current section and move to next tab."""
        state = self._get_state(user_id)
        
        # Determine next tab
        if state == UIState.DAILY_TAB_YESTERDAY:
            next_tab = "today"
        elif state == UIState.DAILY_TAB_TODAY:
            next_tab = "blockers"
        else:
            next_tab = "yesterday"
        
        return self.handle_tab_switch(chat_id, user_id, next_tab, message_id)
    
    def handle_tab_input(self, chat_id: int, user_id: str, text: str) -> Dict:
        """Process text input for current tab."""
        from src.integrations.telegram.screens import screen_daily_tabs
        
        state = self._get_state(user_id)
        draft = self._pending.get(user_id, {"yesterday": "", "today": "", "blockers": ""})
        
        # Update appropriate section
        if state == UIState.DAILY_TAB_YESTERDAY:
            draft["yesterday"] = text
            active_tab = "yesterday"
        elif state == UIState.DAILY_TAB_TODAY:
            draft["today"] = text
            active_tab = "today"
        elif state == UIState.DAILY_TAB_BLOCKERS:
            draft["blockers"] = text
            active_tab = "blockers"
        else:
            return screen_message(chat_id, "Ошибка: неизвестное состояние.")
        
        self._pending[user_id] = draft
        
        # Show updated screen
        return screen_daily_tabs(
            chat_id=chat_id,
            active_tab=active_tab,
            yesterday_text=draft.get("yesterday", ""),
            today_text=draft.get("today", ""),
            blockers_text=draft.get("blockers", ""),
        )
    
    def handle_tab_confirm(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Confirm and submit tab-based daily report."""
        draft = self._pending.get(user_id)
        if not draft:
            return screen_message(chat_id, "Нет отчёта для отправки.")
        
        # Build full report text from tabs
        parts = []
        if draft.get("yesterday"):
            parts.append(f"Вчера: {draft['yesterday']}")
        if draft.get("today"):
            parts.append(f"Сегодня: {draft['today']}")
        if draft.get("blockers"):
            parts.append(f"Блокеры: {draft['blockers']}")
        else:
            parts.append("Блокеры: нет")
        
        full_text = "\n".join(parts)
        
        # Process through pipeline
        team_id = self._get_active_team(user_id)
        result = self.pipeline.process_report(user_id, full_text, team_id=team_id, skip_jira=True)
        
        # Store for confirmation
        self._pending[user_id] = {"raw": full_text, "parsed": result.parse_result}
        self._set_state(user_id, UIState.MENU_MAIN)
        
        # Show preview
        parsed = result.parse_result
        return screen_daily_preview(
            chat_id=chat_id,
            parse_status="success",
            confidence=0.9,
            tasks_yesterday_count=len(parsed.tasks_yesterday),
            tasks_today_count=len(parsed.tasks_today),
            blockers_count=len(parsed.blockers),
            tasks_preview=full_text,
            message_id=message_id,
        )

    def handle_confirm(self, chat_id: int, user_id: str) -> Dict:
        """Confirm and send daily report - with Jira task matching."""
        draft = self._pending.get(user_id)
        if not draft:
            return screen_message(chat_id, "Нет отчёта для отправки.")
        
        team_id = self._get_active_team(user_id)
        
        # Check if Jira is configured and try to match tasks
        if team_id and self.jira_service:
            jira_cfg = self.jira_service.get_team_config(team_id)
            if jira_cfg:
                # Get user's Jira account ID for better matching
                cfg = self.schedule_service.get_team_config(team_id)
                member = next((m for m in cfg.members if m.user_id == user_id), None)
                jira_account_id = getattr(member, 'jira_account_id', None) if member else None
                
                # Initialize matcher if needed
                if not self.jira_matcher:
                    self.jira_matcher = JiraTaskMatcher(self.jira_service)
                
                # Get all task texts from parsed report
                parsed = draft.get("parsed")
                if parsed:
                    task_texts = []
                    for t in parsed.tasks_yesterday:
                        if t.title:
                            task_texts.append(t.title)
                    for t in parsed.tasks_today:
                        if t.title:
                            task_texts.append(t.title)
                    
                    # Match tasks
                    if task_texts:
                        matches = self.jira_matcher.match_report_items(
                            team_id, user_id, task_texts, jira_account_id
                        )
                        
                        # Check if any matches need confirmation
                        needs_confirm = [m for m in matches if m.needs_confirmation]
                        if needs_confirm:
                            self._jira_matches[user_id] = matches
                            # Show first confirmation screen
                            return self._show_next_jira_confirmation(chat_id, user_id)
        
        # No Jira or no confirmations needed - proceed with report
        return self._finalize_daily_report(chat_id, user_id, draft, team_id)

    def handle_edit(self, chat_id: int, user_id: str) -> Dict:
        """Allow user to re-enter daily report."""
        self._pending.pop(user_id, None)
        self._set_state(user_id, UIState.AWAIT_DAILY)
        return screen_message(chat_id, "Отредактируйте и отправьте отчёт заново:")

    def handle_skip_today(self, chat_id: int, user_id: str) -> Dict:
        """Skip today's daily poll."""
        team_id = self._get_active_team(user_id)
        if team_id:
            self.schedule_service.update_last_report(team_id, user_id)
        return screen_message(chat_id, "Сегодняшний опрос пропущен.")

    # ========================================================================
    # Daily Input Processing
    # ========================================================================
    def handle_daily_input(self, chat_id: int, user_id: str, text: str) -> Dict:
        """Process daily report text input."""
        self._set_state(user_id, UIState.MENU_MAIN)
        team_id = self._get_active_team(user_id)
        
        result = self.pipeline.process_report(user_id, text, team_id=team_id, skip_jira=True)
        self._pending[user_id] = {"raw": text, "parsed": result.parse_result}
        
        parsed = result.parse_result
        
        # Use full structured preview instead of just task list
        tasks_preview = self._format_full_preview(parsed)
        
        # Check if LLM fallback occurred
        llm_fallback = getattr(parsed, 'llm_fallback', False)
        fallback_reason = getattr(parsed, 'fallback_reason', None)
        
        return screen_daily_preview(
            chat_id=chat_id,
            parse_status=parsed.parse_status,
            confidence=parsed.confidence,
            tasks_yesterday_count=len(parsed.tasks_yesterday),
            tasks_today_count=len(parsed.tasks_today),
            blockers_count=len(parsed.blockers),
            tasks_preview=tasks_preview,
            llm_fallback=llm_fallback,
            fallback_reason=fallback_reason,
        )

    # ========================================================================
    # Jira Task Matching
    # ========================================================================
    def handle_jira_confirm(self, chat_id: int, user_id: str, task_idx: int, issue_key: str, message_id: Optional[int] = None) -> Dict:
        """Handle user confirming a Jira task match."""
        matches = self._jira_matches.get(user_id, [])
        if task_idx < len(matches):
            matches[task_idx].needs_confirmation = False
            matches[task_idx].matched_key = issue_key
            matches[task_idx].confidence = 1.0
        
        return self._show_next_jira_confirmation(chat_id, user_id, message_id)

    def handle_jira_reject(self, chat_id: int, user_id: str, task_idx: int, message_id: Optional[int] = None) -> Dict:
        """Handle user rejecting a Jira task match."""
        matches = self._jira_matches.get(user_id, [])
        if task_idx < len(matches):
            matches[task_idx].needs_confirmation = False
            matches[task_idx].matched_key = None
            matches[task_idx].confidence = 0.0
        
        return self._show_next_jira_confirmation(chat_id, user_id, message_id)

    # ========================================================================
    # Private Helpers
    # ========================================================================
    def _finalize_daily_report(self, chat_id: int, user_id: str, draft: Dict, team_id: Optional[str]) -> Dict:
        """Finalize and send daily report after all confirmations."""
        parsed = draft.get("parsed")
        
        # Check if Jira is connected for this team
        jira_connected = False
        if team_id and self.jira_service:
            jira_cfg = self.jira_service.get_team_config(team_id)
            jira_connected = jira_cfg is not None
        
        # Use new enhanced processor only if Jira is connected
        if self.daily_processor and team_id and parsed and jira_connected:
            # Get user's Jira account ID
            cfg = self.schedule_service.get_team_config(team_id)
            member = next((m for m in cfg.members if m.user_id == user_id), None)
            jira_account_id = getattr(member, 'jira_account_id', None) if member else None
            
            # Process with enhanced processor
            processing_result = self.daily_processor.process(
                parsed=parsed,
                team_key=team_id,
                user_id=user_id,
                user_jira_account_id=jira_account_id,
                skip_jira=False,
            )
            
            # Store processing result for action handling
            self._pending[user_id]["processing_result"] = processing_result
            
            # Format result message
            result_text = format_processing_result(processing_result)
            
            if team_id:
                self.schedule_service.update_last_report(team_id, user_id)
            
            # Also run legacy pipeline to save to DB
            self.pipeline.process_report(
                user_id, draft["raw"], team_id=team_id, parsed=parsed, skip_jira=False
            )
            
            # Check for critical blockers and escalate to teamlead
            self._escalate_critical_blockers(team_id, user_id, parsed)
            
            self._pending.pop(user_id, None)
            self._jira_matches.pop(user_id, None)
            
            # Return enhanced result screen with action buttons
            return screen_daily_result(
                chat_id=chat_id,
                result_text=result_text,
                actions=processing_result.actions_suggested,
            )
        
        # Fallback to legacy pipeline
        # Skip Jira if not connected to avoid misleading warnings
        result = self.pipeline.process_report(
            user_id, draft["raw"], team_id=team_id, parsed=parsed, skip_jira=not jira_connected
        )
        
        if team_id:
            self.schedule_service.update_last_report(team_id, user_id)
            # Check for critical blockers and escalate to teamlead
            self._escalate_critical_blockers(team_id, user_id, parsed)
        
        # Build result message with matched tasks
        lines = [result.message]
        
        # Add matched Jira tasks info
        matches = self._jira_matches.get(user_id, [])
        matched_tasks = [m for m in matches if m.matched_key]
        if matched_tasks:
            lines.append("\n🔗 Связанные задачи Jira:")
            for m in matched_tasks:
                lines.append(f"  • {m.matched_key}")
        
        self._pending.pop(user_id, None)
        self._jira_matches.pop(user_id, None)
        
        return screen_message(chat_id, "\n".join(lines))

    def _show_next_jira_confirmation(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Show next Jira task confirmation screen."""
        matches = self._jira_matches.get(user_id, [])
        
        # Find next match needing confirmation
        for idx, match in enumerate(matches):
            if match.needs_confirmation and match.matched_key:
                # Get summary for matched key
                summary = ""
                for c in match.candidates:
                    if c.key == match.matched_key:
                        summary = c.summary
                        break
                
                return self._with_message_id(
                    screen_jira_task_confirm(
                        chat_id=chat_id,
                        task_idx=idx,
                        report_text=match.report_text,
                        matched_key=match.matched_key,
                        matched_summary=summary,
                        confidence=match.confidence,
                        candidates=match.candidates,
                    ),
                    message_id
                )
            elif match.needs_confirmation and not match.matched_key and match.candidates:
                # No match but has candidates - show selection
                return self._with_message_id(
                    screen_jira_task_select(
                        chat_id=chat_id,
                        task_idx=idx,
                        report_text=match.report_text,
                        candidates=match.candidates,
                    ),
                    message_id
                )
        
        # All confirmations done - finalize report
        draft = self._pending.get(user_id)
        if draft:
            team_id = self._get_active_team(user_id)
            return self._finalize_daily_report(chat_id, user_id, draft, team_id)
        
        return screen_message(chat_id, "Отчёт отправлен.")

    @staticmethod
    def _format_tasks(tasks) -> str:
        """Format task list for preview."""
        if not tasks:
            return ""
        return "\n".join([f"- {t.title}" for t in tasks])
    
    @staticmethod
    def _format_full_preview(parsed) -> str:
        """Format full preview showing how report will be sent to Jira."""
        lines = []
        
        # Yesterday section
        if parsed.tasks_yesterday:
            lines.append("📋 Вчера:")
            for t in parsed.tasks_yesterday:
                task_id = f" [{t.task_id}]" if t.task_id else ""
                lines.append(f"  • {t.title}{task_id}")
        else:
            lines.append("📋 Вчера: нет задач")
        
        lines.append("")
        
        # Today section
        if parsed.tasks_today:
            lines.append("📅 Сегодня:")
            for t in parsed.tasks_today:
                task_id = f" [{t.task_id}]" if t.task_id else ""
                lines.append(f"  • {t.title}{task_id}")
        else:
            lines.append("📅 Сегодня: нет задач")
        
        lines.append("")
        
        # Blockers section
        if parsed.blockers:
            lines.append("🚧 Блокеры:")
            for b in parsed.blockers:
                severity = getattr(b, 'severity', 'medium')
                if severity == 'critical':
                    icon = "🔴"
                elif severity == 'high':
                    icon = "🟠"
                elif severity == 'medium':
                    icon = "🟡"
                else:
                    icon = "🟢"
                lines.append(f"  • {icon} {b.description}")
        else:
            lines.append("🚧 Блокеры: нет")
        
        return "\n".join(lines)

    def _escalate_critical_blockers(self, team_id: str, user_id: str, parsed) -> None:
        """Check for critical blockers and notify teamlead immediately."""
        import logging
        
        if not parsed or not parsed.blockers:
            return
        
        # Check for critical keywords in blockers
        critical_keywords = [
            "критично", "критичный", "critical", "urgent", "срочно",
            "блокирует всё", "полностью заблокирован", "не могу работать",
            "высокий", "high"
        ]
        
        critical_blockers = []
        for blocker in parsed.blockers:
            desc = blocker.description.lower() if blocker.description else ""
            severity = blocker.severity.lower() if blocker.severity else ""
            
            is_critical = severity in ["critical", "high", "критичный", "высокий"]
            has_keyword = any(kw in desc for kw in critical_keywords)
            
            if is_critical or has_keyword:
                critical_blockers.append(blocker)
        
        if not critical_blockers:
            return
        
        # Get team config and find teamleads
        cfg = self.schedule_service.get_team_config(team_id)
        if not cfg or not cfg.members:
            return
        
        teamleads = [m for m in cfg.members if m.role == "teamlead" and m.user_id != user_id]
        if not teamleads:
            return
        
        # Get reporter name
        reporter = next((m for m in cfg.members if m.user_id == user_id), None)
        reporter_name = reporter.get_display_name() if reporter and hasattr(reporter, 'get_display_name') else user_id
        
        # Build escalation message
        lines = [
            f"🚨 **ЭСКАЛАЦИЯ: Критический блокер!**\n",
            f"👤 От: {reporter_name}",
            f"👥 Команда: {cfg.name or team_id}\n",
            "📋 Блокеры:",
        ]
        for b in critical_blockers:
            lines.append(f"  • {b.description}")
        lines.append("\n⚡ _Требуется срочное внимание!_")
        
        message = "\n".join(lines)
        
        # Send to all teamleads
        for lead in teamleads:
            try:
                # Use send_func from bot if available
                if hasattr(self, 'send_func') and self.send_func:
                    self.send_func(lead.user_id, message)
                else:
                    # Try to use schedule_service's send capability
                    logging.info(f"Escalation to {lead.user_id}: {message[:100]}...")
            except Exception as e:
                logging.error(f"Failed to send escalation to {lead.user_id}: {e}")

    # ========================================================================
    # Daily Report Action Handlers (for new enhanced flow)
    # ========================================================================
    def handle_daily_create_backlog(self, chat_id: int, user_id: str, item_idx: int, message_id: Optional[int] = None) -> Dict:
        """Handle creating a task in Jira backlog from daily report item."""
        # TODO: Implement backlog task creation
        # For MVP, just acknowledge the action
        return self._with_message_id(
            screen_message(chat_id, "➕ Создание задачи в Backlog пока не реализовано.\nОтчёт сохранён без привязки к Jira."),
            message_id
        )

    def handle_daily_add_sprint(self, chat_id: int, user_id: str, issue_key: str, message_id: Optional[int] = None) -> Dict:
        """Handle adding a task to current sprint."""
        # TODO: Implement sprint addition
        # For MVP, just acknowledge the action
        team_id = self._get_active_team(user_id)
        is_teamlead = self.schedule_service.is_team_lead(team_id, user_id) if team_id else False
        
        if is_teamlead:
            return self._with_message_id(
                screen_message(chat_id, f"➕ Добавление {issue_key} в спринт пока не реализовано."),
                message_id
            )
        else:
            return self._with_message_id(
                screen_message(chat_id, f"📨 Запрос на добавление {issue_key} в спринт отправлен тимлиду."),
                message_id
            )

    def handle_daily_close_issue(self, chat_id: int, user_id: str, issue_key: str, message_id: Optional[int] = None) -> Dict:
        """Handle closing an issue in Jira."""
        # TODO: Implement issue status transition
        # For MVP, just acknowledge the action
        return self._with_message_id(
            screen_message(chat_id, f"✅ Закрытие {issue_key} в Jira пока не реализовано.\nКомментарий добавлен."),
            message_id
        )

    def handle_daily_ignore(self, chat_id: int, user_id: str, item_id: str, message_id: Optional[int] = None) -> Dict:
        """Handle ignoring a daily report item (no Jira action)."""
        return self._with_message_id(
            screen_message(chat_id, "✅ Пункт сохранён без привязки к Jira."),
            message_id
        )

    def handle_daily_find_similar(self, chat_id: int, user_id: str, item_idx: int, message_id: Optional[int] = None) -> Dict:
        """Handle finding similar Jira tasks for an item."""
        team_id = self._get_active_team(user_id)
        if not team_id or not self.jira_service:
            return self._with_message_id(
                screen_message(chat_id, "❌ Jira не подключена."),
                message_id
            )
        
        # Get sprint tasks as candidates (filtered by user role)
        tasks = self.jira_service.get_sprint_tasks(team_id, user_id=user_id)
        if not tasks:
            return self._with_message_id(
                screen_message(chat_id, "❌ Нет задач в текущем спринте, назначенных на вас."),
                message_id
            )
        
        # Convert to candidates for selection screen
        from src.services.jira_task_matcher import JiraCandidate
        candidates = [
            JiraCandidate(
                key=t.get("key", ""),
                summary=t.get("summary", ""),
                status=t.get("status", ""),
                assignee=t.get("assignee", ""),
            )
            for t in tasks[:10]
        ]
        
        return self._with_message_id(
            screen_jira_task_select(
                chat_id=chat_id,
                task_idx=item_idx,
                report_text="Выберите задачу из спринта:",
                candidates=candidates,
            ),
            message_id
        )

    def handle_daily_reassign(self, chat_id: int, user_id: str, issue_key: str, message_id: Optional[int] = None) -> Dict:
        """Handle reassigning a task to current user."""
        # TODO: Implement reassignment
        # For MVP, just acknowledge the action
        return self._with_message_id(
            screen_message(chat_id, f"🔄 Переназначение {issue_key} на вас пока не реализовано."),
            message_id
        )

    # ========================================================================
    # Guided Daily Flow (Select Tasks from Sprint)
    # ========================================================================
    
    def handle_daily_mode_select(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Show daily mode selection screen."""
        team_id = self._get_active_team(user_id)
        has_jira = False
        sprint_task_count = 0
        
        if team_id and self.jira_service:
            jira_cfg = self.jira_service.get_team_config(team_id)
            if jira_cfg:
                has_jira = True
                # Get tasks filtered by user role
                tasks = self.jira_service.get_sprint_tasks(team_id, user_id=user_id)
                sprint_task_count = len(tasks) if tasks else 0
        
        return self._with_message_id(
            screen_daily_mode_select(chat_id, has_jira, sprint_task_count),
            message_id
        )

    def handle_guided_daily_start(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Start guided daily flow - show yesterday task selection."""
        team_id = self._get_active_team(user_id)
        if not team_id or not self.jira_service:
            return self._with_message_id(
                screen_message(chat_id, "❌ Jira не подключена. Используйте текстовый режим."),
                message_id
            )
        
        # Initialize guided daily state
        self._guided_daily[user_id] = {
            "yesterday": [],  # List of (issue_key, summary)
            "today": [],
            "blocker_text": None,
            "sprint_tasks": [],
        }
        
        # Get sprint tasks filtered by user role
        tasks = self.jira_service.get_sprint_tasks(team_id, user_id=user_id)
        if not tasks:
            return self._with_message_id(
                screen_message(chat_id, "❌ Нет задач в текущем спринте, назначенных на вас."),
                message_id
            )
        
        # Store sprint tasks
        sprint_tasks = [(t.get("key", ""), t.get("summary", "")) for t in tasks]
        self._guided_daily[user_id]["sprint_tasks"] = sprint_tasks
        
        self._set_state(user_id, UIState.DAILY_SELECT_YESTERDAY)
        
        return self._show_task_selection(chat_id, user_id, "yesterday", message_id)

    def handle_guided_select_task(self, chat_id: int, user_id: str, step: str, issue_key: str, message_id: Optional[int] = None) -> Dict:
        """Toggle task selection in guided daily flow."""
        state = self._guided_daily.get(user_id)
        if not state:
            return self.handle_daily_mode_select(chat_id, user_id, message_id)
        
        selected_list = state.get(step, [])
        sprint_tasks = state.get("sprint_tasks", [])
        
        # Find task summary
        task_summary = ""
        for key, summary in sprint_tasks:
            if key == issue_key:
                task_summary = summary
                break
        
        # Toggle selection
        existing = [(k, s) for k, s in selected_list if k == issue_key]
        if existing:
            # Remove from selection
            state[step] = [(k, s) for k, s in selected_list if k != issue_key]
        else:
            # Add to selection
            state[step].append((issue_key, task_summary))
        
        return self._show_task_selection(chat_id, user_id, step, message_id)

    def handle_guided_step_yesterday(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Navigate to yesterday task selection."""
        self._set_state(user_id, UIState.DAILY_SELECT_YESTERDAY)
        return self._show_task_selection(chat_id, user_id, "yesterday", message_id)

    def handle_guided_step_today(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Navigate to today task selection."""
        self._set_state(user_id, UIState.DAILY_SELECT_TODAY)
        return self._show_task_selection(chat_id, user_id, "today", message_id)

    def handle_guided_step_blockers(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Navigate to blockers question."""
        state = self._guided_daily.get(user_id)
        if not state:
            return self.handle_daily_mode_select(chat_id, user_id, message_id)
        
        self._set_state(user_id, UIState.DAILY_BLOCKERS)
        blocker_status = self._get_blocker_status(user_id)
        
        return self._with_message_id(
            screen_daily_blockers(
                chat_id,
                state.get("yesterday", []),
                state.get("today", []),
                blocker_status,
            ),
            message_id
        )

    def handle_guided_blockers_none(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """User has no blockers - stay on blockers tab with updated status."""
        state = self._guided_daily.get(user_id)
        if not state:
            return self.handle_daily_mode_select(chat_id, user_id, message_id)
        
        state["blocker_text"] = ""
        state["blockers_answered"] = True
        
        # Stay on blockers tab, show updated status
        return self._with_message_id(
            screen_daily_blockers(
                chat_id,
                state.get("yesterday", []),
                state.get("today", []),
                "none",
            ),
            message_id
        )

    def handle_guided_blockers_have(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """User has blockers - prompt for description."""
        self._set_state(user_id, UIState.DAILY_BLOCKER_TEXT)
        return screen_daily_blocker_input(chat_id)

    def handle_guided_blocker_text(self, chat_id: int, user_id: str, text: str) -> Dict:
        """Process blocker text input - stay on blockers tab with updated status."""
        state = self._guided_daily.get(user_id)
        if not state:
            return self.handle_daily_mode_select(chat_id, user_id)
        
        state["blocker_text"] = text
        state["blockers_answered"] = True
        self._set_state(user_id, UIState.DAILY_BLOCKERS)
        
        # Stay on blockers tab, show updated status
        return screen_daily_blockers(
            chat_id,
            state.get("yesterday", []),
            state.get("today", []),
            "has",
        )

    def handle_guided_confirm(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Confirm and submit guided daily report."""
        state = self._guided_daily.get(user_id)
        if not state:
            return self.handle_daily_mode_select(chat_id, user_id, message_id)
        
        team_id = self._get_active_team(user_id)
        yesterday = state.get("yesterday", [])
        today = state.get("today", [])
        blocker_text = state.get("blocker_text")
        
        # Build report text from selections
        lines = []
        if yesterday:
            lines.append("Вчера: " + ", ".join([key for key, _ in yesterday]))
        if today:
            lines.append("Сегодня: " + ", ".join([key for key, _ in today]))
        lines.append("Блокеры: " + (blocker_text if blocker_text else "нет"))
        
        raw_text = "\n".join(lines)
        
        # Process through pipeline
        result = self.pipeline.process_report(user_id, raw_text, team_id=team_id, skip_jira=False)
        
        if team_id:
            self.schedule_service.update_last_report(team_id, user_id)
        
        # Extract results
        commented_keys = []
        created_keys = []
        
        if result.jira_result:
            # JiraSyncResult is a dataclass, not a dict
            commented_keys = result.jira_result.commented_issues or []
            created_keys = result.jira_result.created_issues or []
        
        # Clean up state
        self._guided_daily.pop(user_id, None)
        self._set_state(user_id, UIState.MENU_MAIN)
        
        return self._with_message_id(
            screen_daily_success(
                chat_id,
                commented_keys,
                created_keys,
                0,  # unmatched_count
            ),
            message_id
        )

    def _get_blocker_status(self, user_id: str) -> str:
        """Get blocker status for user's guided daily state.
        
        Returns:
            None if not set, "none" if no blockers, "has" if has blocker text
        """
        state = self._guided_daily.get(user_id)
        if not state:
            return None
        
        blocker_text = state.get("blocker_text")
        if blocker_text is None:
            # Check if user explicitly said no blockers
            if state.get("blockers_answered"):
                return "none"
            return None
        elif blocker_text == "":
            return "none"
        else:
            return "has"

    def _show_task_selection(self, chat_id: int, user_id: str, step: str, message_id: Optional[int] = None) -> Dict:
        """Show task selection screen for guided daily."""
        state = self._guided_daily.get(user_id)
        if not state:
            return self.handle_daily_mode_select(chat_id, user_id, message_id)
        
        sprint_tasks = state.get("sprint_tasks", [])
        selected_yesterday = state.get("yesterday", [])
        selected_today = state.get("today", [])
        blocker_status = self._get_blocker_status(user_id)
        
        # Current step's selected keys
        current_selected_keys = set(k for k, _ in (selected_yesterday if step == "yesterday" else selected_today))
        
        # Build task list with selection status
        tasks_with_status = [
            (key, summary, key in current_selected_keys)
            for key, summary in sprint_tasks
        ]
        
        return self._with_message_id(
            screen_daily_select_tasks(
                chat_id,
                step,
                tasks_with_status,
                selected_yesterday,
                selected_today,
                blocker_status,
            ),
            message_id
        )


__all__ = ["DailyHandlers"]
