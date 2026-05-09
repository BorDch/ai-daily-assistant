"""Enhanced Jira lookup for daily report processing.

Performs Jira lookups with sprint awareness, assignee checks, and status validation.
"""
from __future__ import annotations

import logging
from typing import Dict, List, Optional, Tuple

from src.application.daily.models import (
    JiraLookupStatus,
    JiraLookupResult,
    JiraIssueInfo,
    Risk,
    RiskType,
    DailyItem,
    TaskIntent,
)
from src.application.daily.intent_detector import (
    extract_jira_keys,
    detect_intent,
    analyze_missing_key,
    check_status_mismatch,
)
from src.services.jira_integration_service import JiraIntegrationService

logger = logging.getLogger("bot.jira_lookup")


class JiraLookupService:
    """Service for looking up Jira issues with enhanced checks."""

    def __init__(self, jira_service: JiraIntegrationService):
        self.jira_service = jira_service
        self._sprint_cache: Dict[str, Tuple[int, str]] = {}  # team_key -> (sprint_id, sprint_name)
        self._sprint_issues_cache: Dict[str, List[str]] = {}  # team_key -> [issue_keys]

    def lookup_item(
        self,
        team_key: str,
        item: DailyItem,
        user_jira_account_id: Optional[str] = None,
        project_key: Optional[str] = None,
    ) -> JiraLookupResult:
        """Look up a daily item in Jira.
        
        Args:
            team_key: Team identifier
            item: The daily item to look up
            user_jira_account_id: User's linked Jira account ID
            project_key: Configured project key for the team
            
        Returns:
            JiraLookupResult with status, issue info, and risks
        """
        # Extract explicit key from item
        explicit_key = item.explicit_key
        if not explicit_key:
            keys = extract_jira_keys(item.raw_text)
            explicit_key = keys[0] if keys else None
        
        if not explicit_key:
            # No explicit key - need fuzzy matching (handled separately)
            return JiraLookupResult(
                status=JiraLookupStatus.AMBIGUOUS,
                reason="Не указан ключ задачи Jira",
            )
        
        # Try to get issue from Jira FIRST (before checking project prefix)
        # This allows finding tasks from other projects in the same Jira workspace
        client = self.jira_service.get_jira_client(team_key)
        if not client:
            return JiraLookupResult(
                status=JiraLookupStatus.NOT_FOUND,
                reason="Jira не подключена для команды",
            )
        
        try:
            issue_data = client.get_issue(
                explicit_key,
                fields=["summary", "status", "assignee", "sprint", "duedate", "priority"]
            )
        except RuntimeError as e:
            error_str = str(e)
            if "404" in error_str:
                # Task not found by key - try searching by summary text
                # This handles cases where user writes "BOT-5" but actual key is "NEUR-5 BOT-5 ..."
                logger.info("jira_key_not_found: %s, trying summary search", explicit_key)
                found_issue = self._search_by_summary(team_key, explicit_key, project_key)
                if found_issue:
                    logger.info("jira_found_by_summary: %s -> %s", explicit_key, found_issue.key)
                    # Re-run lookup with the found key
                    item.explicit_key = found_issue.key
                    return JiraLookupResult(
                        status=JiraLookupStatus.MATCHED,
                        issue=found_issue,
                        reason=f"Найдена по тексту: {found_issue.key}",
                    )
                
                # Not found even by summary - check if it's from a different project
                key_prefix = explicit_key.split("-")[0]
                if project_key and key_prefix != project_key:
                    reason_code, reason_msg = analyze_missing_key(explicit_key, project_key)
                    return JiraLookupResult(
                        status=JiraLookupStatus.WRONG_PROJECT,
                        reason=reason_msg,
                        risks=[Risk(
                            risk_type=RiskType.NOT_FOUND,
                            issue_key=explicit_key,
                            description=reason_msg,
                            severity="medium",
                        )],
                    )
                return JiraLookupResult(
                    status=JiraLookupStatus.NOT_FOUND,
                    reason=f"Задача {explicit_key} не найдена в Jira",
                    risks=[Risk(
                        risk_type=RiskType.NOT_FOUND,
                        issue_key=explicit_key,
                        description=f"Задача {explicit_key} не найдена",
                        severity="medium",
                    )],
                )
            elif "403" in error_str:
                return JiraLookupResult(
                    status=JiraLookupStatus.FORBIDDEN,
                    reason=f"Нет доступа к задаче {explicit_key}",
                    risks=[Risk(
                        risk_type=RiskType.NOT_FOUND,
                        issue_key=explicit_key,
                        description=f"Нет прав на просмотр {explicit_key}",
                        severity="high",
                    )],
                )
            else:
                logger.error("jira_lookup_error: %s", e)
                return JiraLookupResult(
                    status=JiraLookupStatus.NOT_FOUND,
                    reason=f"Ошибка при запросе к Jira: {e}",
                )
        
        # Parse issue data
        fields = issue_data.get("fields", {})
        status_obj = fields.get("status", {})
        assignee_obj = fields.get("assignee") or {}
        sprint_field = fields.get("sprint")  # May be None or object
        
        issue_info = JiraIssueInfo(
            key=explicit_key,
            summary=fields.get("summary", ""),
            status=status_obj.get("name", "Unknown"),
            status_category=status_obj.get("statusCategory", {}).get("key", ""),
            assignee_id=assignee_obj.get("accountId"),
            assignee_name=assignee_obj.get("displayName"),
            sprint_id=sprint_field.get("id") if isinstance(sprint_field, dict) else None,
            sprint_name=sprint_field.get("name") if isinstance(sprint_field, dict) else None,
            due_date=fields.get("duedate"),
            priority=fields.get("priority", {}).get("name") if fields.get("priority") else None,
        )
        
        # Check for risks
        risks = self._check_risks(item, issue_info, user_jira_account_id, team_key)
        
        # Determine final status - check if issue is in active sprint
        status = JiraLookupStatus.MATCHED
        sprint_issue_keys = self.get_sprint_issue_keys(team_key)
        if sprint_issue_keys and explicit_key not in sprint_issue_keys:
            # Task exists but not in active sprint
            status = JiraLookupStatus.OUT_OF_SPRINT
        
        return JiraLookupResult(
            status=status,
            issue=issue_info,
            risks=risks,
            reason="Задача найдена" if status == JiraLookupStatus.MATCHED else "Задача не в текущем спринте",
        )

    def lookup_items(
        self,
        team_key: str,
        items: List[DailyItem],
        user_jira_account_id: Optional[str] = None,
    ) -> List[Tuple[DailyItem, JiraLookupResult]]:
        """Look up multiple daily items in Jira.
        
        Args:
            team_key: Team identifier
            items: List of daily items to look up
            user_jira_account_id: User's linked Jira account ID
            
        Returns:
            List of (item, result) tuples
        """
        # Get project key for the team
        cfg = self.jira_service.get_team_config(team_key)
        project_key = cfg.project_key if cfg else None
        
        results = []
        for item in items:
            result = self.lookup_item(team_key, item, user_jira_account_id, project_key)
            item.lookup_result = result
            results.append((item, result))
        
        return results

    def _check_risks(
        self,
        item: DailyItem,
        issue: JiraIssueInfo,
        user_jira_account_id: Optional[str],
        team_key: str,
    ) -> List[Risk]:
        """Check for risks based on item intent and Jira issue state."""
        risks = []
        
        # 1. Check status mismatch
        if item.intent != TaskIntent.UNKNOWN:
            mismatch = check_status_mismatch(item.intent, issue.status_category)
            if mismatch:
                risks.append(Risk(
                    risk_type=RiskType.STATUS_MISMATCH,
                    issue_key=issue.key,
                    description=mismatch,
                    severity="medium",
                ))
        
        # 2. Check assignee mismatch
        if user_jira_account_id and issue.assignee_id:
            if issue.assignee_id != user_jira_account_id:
                risks.append(Risk(
                    risk_type=RiskType.WRONG_ASSIGNEE,
                    issue_key=issue.key,
                    description=f"Задача назначена на {issue.assignee_name or 'другого человека'}",
                    severity="low",
                ))
        
        # 3. Check if out of sprint - use cached sprint issue keys for reliable check
        sprint_issue_keys = self.get_sprint_issue_keys(team_key)
        if sprint_issue_keys and issue.key not in sprint_issue_keys:
            risks.append(Risk(
                risk_type=RiskType.OUT_OF_SPRINT,
                issue_key=issue.key,
                description="Задача не в текущем спринте",
                severity="medium",
            ))
        
        # 4. Check overdue
        if issue.due_date:
            from datetime import date
            try:
                due = date.fromisoformat(issue.due_date[:10])
                if due < date.today() and issue.status_category != "done":
                    risks.append(Risk(
                        risk_type=RiskType.OVERDUE,
                        issue_key=issue.key,
                        description=f"Задача просрочена (срок: {issue.due_date[:10]})",
                        severity="high",
                    ))
            except (ValueError, TypeError):
                pass
        
        return risks

    def _get_active_sprint_id(self, team_key: str) -> Optional[int]:
        """Get active sprint ID for a team (cached)."""
        if team_key in self._sprint_cache:
            return self._sprint_cache[team_key][0]
        
        sprint_info = self.jira_service.get_active_sprint_info(team_key)
        if sprint_info:
            sprint_id = sprint_info.get("id")
            sprint_name = sprint_info.get("name", "")
            self._sprint_cache[team_key] = (sprint_id, sprint_name)
            return sprint_id
        
        return None

    def get_sprint_issue_keys(self, team_key: str) -> List[str]:
        """Get all issue keys in the active sprint."""
        if team_key in self._sprint_issues_cache:
            return self._sprint_issues_cache[team_key]
        
        tasks = self.jira_service.get_sprint_tasks(team_key)
        keys = [t.get("key", "") for t in tasks if t.get("key")]
        self._sprint_issues_cache[team_key] = keys
        return keys

    def clear_cache(self):
        """Clear cached sprint data."""
        self._sprint_cache.clear()
        self._sprint_issues_cache.clear()

    def _search_by_summary(
        self,
        team_key: str,
        search_text: str,
        project_key: Optional[str] = None,
    ) -> Optional[JiraIssueInfo]:
        """Search for issue by text in summary.
        
        This is a fallback when direct key lookup fails.
        Handles cases where user writes "BOT-5" but actual key is "NEUR-5 BOT-5 ...".
        
        Args:
            team_key: Team identifier
            search_text: Text to search for in summary (e.g., "BOT-5")
            project_key: Optional project key to filter results
            
        Returns:
            JiraIssueInfo if found, None otherwise
        """
        client = self.jira_service.get_jira_client(team_key)
        if not client:
            return None
        
        try:
            # Build JQL to search by summary text
            # First try WITHOUT project filter to find issues across all accessible projects
            # This handles cases where user writes "BOT-5" but task is in project NEUR
            jql = f'summary ~ "{search_text}" ORDER BY updated DESC'
            
            logger.info("jira_summary_search_jql: %s", jql)
            
            issues = client.search_issues(
                jql,
                fields=["summary", "status", "assignee", "duedate", "priority"],
                max_results=5,
            )
            
            logger.info("jira_summary_search_results: %s -> %d issues", search_text, len(issues))
            
            if not issues:
                return None
            
            # Return the first match
            issue = issues[0]
            fields = issue.get("fields", {})
            status_obj = fields.get("status", {})
            assignee_obj = fields.get("assignee") or {}
            
            return JiraIssueInfo(
                key=issue.get("key", ""),
                summary=fields.get("summary", ""),
                status=status_obj.get("name", "Unknown"),
                status_category=status_obj.get("statusCategory", {}).get("key", ""),
                assignee_id=assignee_obj.get("accountId"),
                assignee_name=assignee_obj.get("displayName"),
                due_date=fields.get("duedate"),
                priority=fields.get("priority", {}).get("name") if fields.get("priority") else None,
            )
        except Exception as e:
            logger.warning("jira_summary_search_failed: %s - %s", search_text, e)
            return None


__all__ = ["JiraLookupService"]
