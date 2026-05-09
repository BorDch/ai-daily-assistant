"""Enhanced Daily Report Processor.

Processes daily reports with full Jira integration:
- Intent detection
- Jira lookup with sprint/assignee/status checks
- Blocker classification
- Risk detection
- Action suggestions
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Dict, List, Optional, Callable

from src.application.daily.models import (
    DailyItem,
    DailyProcessingResult,
    JiraLookupStatus,
    ActionTaken,
    ActionSuggested,
    Risk,
    RiskType,
    BlockerInfo,
    TaskIntent,
)
from src.application.daily.intent_detector import (
    detect_intent,
    extract_jira_keys,
    parse_blocker,
)
from src.application.daily.jira_lookup import JiraLookupService
from src.application.daily.jira_actions import add_daily_comment, add_blocker_comment
from src.domain.models import ParseResult, Task, Blocker
from src.services.jira_integration_service import JiraIntegrationService

logger = logging.getLogger("bot.daily_processor")


class DailyReportProcessor:
    """Processes daily reports with enhanced Jira integration."""

    def __init__(
        self,
        jira_service: Optional[JiraIntegrationService] = None,
        user_display_name: Optional[str] = None,
    ):
        self.jira_service = jira_service
        self.lookup_service = JiraLookupService(jira_service) if jira_service else None
        self.user_display_name = user_display_name or "Unknown User"

    def process(
        self,
        parsed: ParseResult,
        team_key: str,
        user_id: str,
        user_jira_account_id: Optional[str] = None,
        skip_jira: bool = False,
    ) -> DailyProcessingResult:
        """Process a parsed daily report.
        
        Args:
            parsed: Parsed daily report from ParserRouter
            team_key: Team identifier
            user_id: Telegram user ID
            user_jira_account_id: User's linked Jira account ID
            skip_jira: If True, skip Jira operations (for preview)
            
        Returns:
            DailyProcessingResult with all items, risks, and suggested actions
        """
        result = DailyProcessingResult(items=[])
        
        # Convert parsed tasks to DailyItems
        items = self._convert_to_daily_items(parsed)
        result.items = items
        
        # Process blockers
        result.blockers = self._process_blockers(parsed.blockers)
        
        if skip_jira or not self.lookup_service:
            # Just return items without Jira lookup
            result.total_tasks = len([i for i in items if i.section != "blocker"])
            return result
        
        # Perform Jira lookups
        task_items = [i for i in items if i.section != "blocker"]
        lookup_results = self.lookup_service.lookup_items(
            team_key, task_items, user_jira_account_id
        )
        
        # Collect stats and risks
        for item, lookup in lookup_results:
            result.total_tasks += 1
            
            if lookup.status == JiraLookupStatus.MATCHED:
                result.matched_tasks += 1
                # Add comment to Jira
                if self.jira_service and lookup.issue:
                    try:
                        success = add_daily_comment(
                            self.jira_service, team_key, lookup.issue.key, 
                            item, self.user_display_name
                        )
                        if success:
                            result.actions_taken.append(ActionTaken(
                                action_type="comment_added",
                                issue_key=lookup.issue.key,
                                description=f"Комментарий добавлен в {lookup.issue.key}",
                            ))
                    except Exception as e:
                        logger.error("Failed to add comment to %s: %s", lookup.issue.key, e)
            
            elif lookup.status == JiraLookupStatus.OUT_OF_SPRINT:
                result.matched_tasks += 1  # Still matched, just not in sprint
                # Suggest adding to sprint
                result.actions_suggested.append(ActionSuggested(
                    action_id=f"add_sprint_{item.explicit_key}",
                    action_type="add_to_sprint",
                    label="➕ Добавить в спринт",
                    issue_key=item.explicit_key,
                ))
            
            elif lookup.status in [JiraLookupStatus.NOT_FOUND, JiraLookupStatus.WRONG_PROJECT]:
                result.not_found_tasks += 1
                # Suggest creating in backlog
                # Truncate title for button (max ~30 chars)
                short_title = item.raw_text[:20] + "..." if len(item.raw_text) > 23 else item.raw_text
                result.actions_suggested.append(ActionSuggested(
                    action_id=f"create_{len(result.actions_suggested)}",
                    action_type="create_backlog",
                    label=f"➕ Создать «{short_title}» в Jira?",
                    issue_key=item.explicit_key,
                    item_index=items.index(item),
                ))
            
            elif lookup.status == JiraLookupStatus.AMBIGUOUS:
                # Need user to select from candidates
                result.actions_suggested.append(ActionSuggested(
                    action_id=f"select_{len(result.actions_suggested)}",
                    action_type="select_issue",
                    label="🔍 Выбрать задачу",
                    item_index=items.index(item),
                ))
            
            # Collect risks
            result.all_risks.extend(lookup.risks)
        
        # Generate suggested actions for status mismatches
        for risk in result.all_risks:
            if risk.risk_type == RiskType.STATUS_MISMATCH and risk.issue_key:
                result.actions_suggested.append(ActionSuggested(
                    action_id=f"close_{risk.issue_key}",
                    action_type="close_issue",
                    label="✅ Закрыть в Jira",
                    issue_key=risk.issue_key,
                ))
        
        # Handle blocker escalation
        for blocker in result.blockers:
            if blocker.needs_escalation:
                result.actions_taken.append(ActionTaken(
                    action_type="blocker_escalated",
                    issue_key=blocker.related_task_key,
                    description=f"Блокер эскалирован: {blocker.description[:50]}...",
                ))
        
        return result

    def _convert_to_daily_items(self, parsed: ParseResult) -> List[DailyItem]:
        """Convert ParseResult to list of DailyItems with intent detection."""
        items = []
        
        # Yesterday tasks
        for task in parsed.tasks_yesterday:
            keys = extract_jira_keys(task.title) if task.title else []
            explicit_key = task.task_id or (keys[0] if keys else None)
            
            item = DailyItem(
                raw_text=task.title or "",
                section="yesterday",
                explicit_key=explicit_key,
                intent=detect_intent(task.title or ""),
            )
            items.append(item)
        
        # Today tasks
        for task in parsed.tasks_today:
            keys = extract_jira_keys(task.title) if task.title else []
            explicit_key = task.task_id or (keys[0] if keys else None)
            
            item = DailyItem(
                raw_text=task.title or "",
                section="today",
                explicit_key=explicit_key,
                intent=detect_intent(task.title or ""),
            )
            items.append(item)
        
        return items

    def _process_blockers(self, blockers: List[Blocker]) -> List[BlockerInfo]:
        """Process blockers and classify them."""
        result = []
        for blocker in blockers:
            info = parse_blocker(blocker.description)
            # Override with related_task from original blocker if present
            if blocker.related_task:
                info.related_task_key = blocker.related_task
            result.append(info)
        return result

    @staticmethod
    def _get_intent_label(intent: TaskIntent) -> str:
        """Get human-readable label for intent."""
        labels = {
            TaskIntent.COMPLETED: "✅ Завершено",
            TaskIntent.IN_REVIEW: "👀 На ревью",
            TaskIntent.IN_PROGRESS: "🔄 В работе",
            TaskIntent.WILL_START: "🚀 Планирую начать",
            TaskIntent.WILL_CONTINUE: "➡️ Продолжу",
            TaskIntent.WILL_FINISH: "🏁 Планирую завершить",
            TaskIntent.UNKNOWN: "📝 Работа",
        }
        return labels.get(intent, "📝 Работа")


def format_processing_result(result: DailyProcessingResult) -> str:
    """Format processing result for user display.
    
    Args:
        result: The processing result
        
    Returns:
        Formatted message string
    """
    lines = []
    
    # Header based on overall status
    if result.has_issues():
        lines.append("⚠️ Отчёт принят с замечаниями")
    else:
        lines.append("✅ Отчёт записан")
    
    lines.append("")
    
    # Yesterday section
    yesterday_items = [i for i in result.items if i.section == "yesterday"]
    if yesterday_items:
        lines.append("📋 Вчера:")
        for item in yesterday_items:
            status_emoji = _get_status_emoji(item)
            key_str = item.explicit_key or "—"
            summary = ""
            if item.lookup_result and item.lookup_result.issue:
                summary = f' "{item.lookup_result.issue.summary[:30]}..."'
            lines.append(f"  • {key_str}{summary} — {status_emoji}")
        lines.append("")
    
    # Today section
    today_items = [i for i in result.items if i.section == "today"]
    if today_items:
        lines.append("📅 Сегодня:")
        for item in today_items:
            status_emoji = _get_status_emoji(item)
            key_str = item.explicit_key or "—"
            summary = ""
            if item.lookup_result and item.lookup_result.issue:
                summary = f' "{item.lookup_result.issue.summary[:30]}..."'
            lines.append(f"  • {key_str}{summary} — {status_emoji}")
        lines.append("")
    
    # Blockers section
    if result.blockers:
        lines.append("🚧 Блокеры:")
        for blocker in result.blockers:
            severity_emoji = _get_severity_emoji(blocker.severity)
            lines.append(f"  • {severity_emoji} {blocker.description[:50]}")
            if blocker.needs_escalation:
                lines.append("    → Эскалировано тимлиду")
        lines.append("")
    
    # Risks section
    if result.all_risks:
        lines.append("⚠️ Риски:")
        for risk in result.all_risks:
            lines.append(f"  • {risk.issue_key}: {risk.description}")
        lines.append("")
    
    # Stats
    lines.append(f"📊 Статистика: {result.matched_tasks}/{result.total_tasks} задач сопоставлено")
    if result.not_found_tasks > 0:
        lines.append(f"   ⚠️ Не найдено: {result.not_found_tasks}")
    
    return "\n".join(lines)


def _get_status_emoji(item: DailyItem) -> str:
    """Get status emoji for an item based on lookup result."""
    if not item.lookup_result:
        return "⏳ ожидает"
    
    status = item.lookup_result.status
    if status == JiraLookupStatus.MATCHED:
        return "✅ записано"
    elif status == JiraLookupStatus.OUT_OF_SPRINT:
        return "⚠️ не в спринте"
    elif status == JiraLookupStatus.NOT_FOUND:
        return "⚠️ не найдена"
    elif status == JiraLookupStatus.WRONG_PROJECT:
        return "⚠️ не найдена в Jira"
    elif status == JiraLookupStatus.FORBIDDEN:
        return "🚫 нет доступа"
    elif status == JiraLookupStatus.AMBIGUOUS:
        return "❓ уточнить"
    
    return "—"


def _get_severity_emoji(severity) -> str:
    """Get emoji for blocker severity."""
    from src.application.daily.models import BlockerSeverity
    
    if severity == BlockerSeverity.CRITICAL:
        return "🔴"
    elif severity == BlockerSeverity.HIGH:
        return "🟠"
    elif severity == BlockerSeverity.MEDIUM:
        return "🟡"
    else:
        return "🟢"


__all__ = [
    "DailyReportProcessor",
    "format_processing_result",
]
