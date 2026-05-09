from __future__ import annotations

from typing import List

from src.domain.models import ParseResult
from src.integrations.jira.service import JiraSyncResult


def format_parse_result(result: ParseResult) -> str:
    lines: List[str] = [
        f"Вчера: {len(result.tasks_yesterday)} | Сегодня: {len(result.tasks_today)} | Блокеры: {len(result.blockers)}",
    ]
    return "\n".join(lines)


def format_jira_sync(jira_result: JiraSyncResult) -> str:
    parts: List[str] = []
    if jira_result.created_issues:
        parts.append("Созданы: " + ", ".join(jira_result.created_issues))
    if jira_result.commented_issues:
        parts.append("Обновлены: " + ", ".join(jira_result.commented_issues))
    return "\n".join(parts) if parts else "Jira: без изменений."


def build_reply(result: ParseResult, jira_result: JiraSyncResult | None) -> str:
    lines: List[str] = [format_parse_result(result)]
    if jira_result:
        lines.append(format_jira_sync(jira_result))
    else:
        lines.append("Jira не дергали (parse_status=invalid).")
    return "\n".join(lines)


__all__ = ["format_parse_result", "format_jira_sync", "build_reply"]
