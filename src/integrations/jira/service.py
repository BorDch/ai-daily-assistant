from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

from src.domain.models import ParseResult
from src.integrations.jira.client import JiraClient, JiraConfig
from src.integrations.jira.mappers import extract_issue_keys, make_comment_body, make_issue_payload


@dataclass
class JiraSyncResult:
    created_issues: List[str] = field(default_factory=list)
    commented_issues: List[str] = field(default_factory=list)
    missing_or_forbidden: List[str] = field(default_factory=list)


class JiraService:
    """Application-facing Jira adapter with simple mapping logic."""

    def __init__(self, client: JiraClient, config: JiraConfig):
        self.client = client
        self.config = config

    def sync_daily_report(self, parsed: ParseResult, reporter: str) -> JiraSyncResult:
        result = JiraSyncResult()
        existing_keys = extract_issue_keys(parsed.tasks_yesterday + parsed.tasks_today)
        # Comment on existing issues if we have keys
        comment_body = make_comment_body(parsed)
        for issue_key in existing_keys:
            try:
                self.client.add_comment(issue_key, comment_body)
                result.commented_issues.append(issue_key)
            except Exception as exc:  # noqa: BLE001
                # Jira returns 404 for missing issues and also when the user has no Browse permission.
                if "Jira HTTP error 404" in str(exc):
                    result.missing_or_forbidden.append(issue_key)
                    continue
                raise

        # Create issues for tasks without IDs
        for task in parsed.tasks_today:
            # Also create an issue if user provided a key that doesn't exist / not accessible.
            if task.task_id and task.task_id not in result.missing_or_forbidden:
                continue
            payload = make_issue_payload(task, self.config)
            issue_key = self.client.create_issue(payload)
            if issue_key:
                result.created_issues.append(issue_key)
        return result


__all__ = ["JiraService", "JiraSyncResult"]
