from __future__ import annotations

from typing import Dict, List

from src.domain.models import ParseResult, Task
from src.integrations.jira.client import JiraConfig


def make_adf_text(text: str) -> Dict:
    """
    Build a minimal Atlassian Document Format (ADF) structure for plain text.
    Jira Cloud REST v3 expects description and comment body in ADF.
    """
    return {
        "type": "doc",
        "version": 1,
        "content": [
            {
                "type": "paragraph",
                "content": [
                    {
                        "type": "text",
                        "text": text,
                    }
                ],
            }
        ],
    }


def make_issue_payload(task: Task, config: JiraConfig) -> Dict:
    description_text = f"Status: {task.status}\nSource: Telegram daily bot"
    return {
        "fields": {
            "project": {"key": config.project_key},
            "issuetype": {"name": config.default_issue_type},
            "summary": task.title[:255],
            "description": make_adf_text(description_text),
        }
    }


def make_comment_body(result: ParseResult) -> Dict:
    lines: List[str] = ["Daily report:"]
    if result.tasks_yesterday:
        lines.append("Yesterday:")
        lines.extend([f"- {t.title} ({t.task_id or 'no id'})" for t in result.tasks_yesterday])
    if result.tasks_today:
        lines.append("Today:")
        lines.extend([f"- {t.title} ({t.task_id or 'no id'})" for t in result.tasks_today])
    if result.blockers:
        lines.append("Blockers:")
        lines.extend(
            [f"- {b.description} [{b.severity}] ({b.related_task or 'no id'})" for b in result.blockers]
        )
    text = "\n".join(lines)
    return make_adf_text(text)


def extract_issue_keys(tasks: list[Task]) -> list[str]:
    return [t.task_id for t in tasks if t.task_id]


__all__ = ["make_issue_payload", "make_comment_body", "extract_issue_keys", "make_adf_text"]
