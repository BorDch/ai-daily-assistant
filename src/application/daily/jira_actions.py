"""Jira actions for daily report processing.

Implements actions like:
- Adding comments to Jira issues
- Creating backlog issues
- Transitioning issue status
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Dict, Optional

from src.application.daily.models import (
    DailyItem,
    TaskIntent,
    BlockerInfo,
    BlockerSeverity,
)
from src.services.jira_integration_service import JiraIntegrationService

logger = logging.getLogger("bot.jira_actions")


def create_backlog_issue(
    jira_service: JiraIntegrationService,
    team_key: str,
    item: DailyItem,
    user_display_name: str,
    user_tg_username: Optional[str] = None,
    user_jira_account_id: Optional[str] = None,
) -> Optional[str]:
    """Create a new issue in Jira Backlog from a daily report item.
    
    Args:
        jira_service: JiraIntegrationService instance
        team_key: Team identifier
        item: DailyItem to create issue from
        user_display_name: User's display name
        user_tg_username: User's Telegram username
        user_jira_account_id: User's Jira account ID for assignment
        
    Returns:
        Created issue key (e.g., "NEUR-123") or None if failed
    """
    client = jira_service.get_jira_client(team_key)
    if not client:
        logger.error("No Jira client for team %s", team_key)
        return None
    
    cfg = jira_service.get_team_config(team_key)
    if not cfg:
        logger.error("No Jira config for team %s", team_key)
        return None
    
    # Generate summary from item
    summary = _generate_summary(item)
    
    # Build description in Atlassian Document Format (ADF)
    description = _build_description_adf(item, user_display_name, user_tg_username)
    
    # Build payload
    payload = {
        "fields": {
            "project": {"key": cfg.project_key},
            "issuetype": {"name": "Task"},
            "summary": summary,
            "description": description,
        }
    }
    
    # Assign to user if they have linked Jira account
    if user_jira_account_id:
        payload["fields"]["assignee"] = {"accountId": user_jira_account_id}
    
    try:
        result = client.create_issue(payload)
        issue_key = result if isinstance(result, str) else result.get("key", "")
        logger.info("Created backlog issue %s from daily item", issue_key)
        return issue_key
    except Exception as e:
        logger.error("Failed to create backlog issue: %s", e)
        return None


def create_blocker_issue(
    jira_service: JiraIntegrationService,
    team_key: str,
    blocker: BlockerInfo,
    user_display_name: str,
    user_tg_username: Optional[str] = None,
) -> Optional[str]:
    """Create a Bug/Task issue for a blocker.
    
    Args:
        jira_service: JiraIntegrationService instance
        team_key: Team identifier
        blocker: BlockerInfo to create issue from
        user_display_name: User's display name
        user_tg_username: User's Telegram username
        
    Returns:
        Created issue key or None if failed
    """
    client = jira_service.get_jira_client(team_key)
    if not client:
        return None
    
    cfg = jira_service.get_team_config(team_key)
    if not cfg:
        return None
    
    # Determine issue type based on blocker type
    issue_type = "Bug" if blocker.severity == BlockerSeverity.CRITICAL else "Task"
    
    # Generate summary
    summary = f"[Blocker] {blocker.description[:80]}"
    if len(blocker.description) > 80:
        summary = summary[:77] + "..."
    
    # Build description
    description = _build_blocker_description_adf(blocker, user_display_name, user_tg_username)
    
    # Determine priority
    priority = _severity_to_priority(blocker.severity)
    
    payload = {
        "fields": {
            "project": {"key": cfg.project_key},
            "issuetype": {"name": issue_type},
            "summary": summary,
            "description": description,
        }
    }
    
    if priority:
        payload["fields"]["priority"] = {"name": priority}
    
    try:
        result = client.create_issue(payload)
        issue_key = result if isinstance(result, str) else result.get("key", "")
        logger.info("Created blocker issue %s", issue_key)
        return issue_key
    except Exception as e:
        logger.error("Failed to create blocker issue: %s", e)
        return None


def add_daily_comment(
    jira_service: JiraIntegrationService,
    team_key: str,
    issue_key: str,
    item: DailyItem,
    user_display_name: str,
) -> bool:
    """Add a daily report comment to a Jira issue.
    
    Args:
        jira_service: JiraIntegrationService instance
        team_key: Team identifier
        issue_key: Jira issue key (e.g., "NEUR-42")
        item: DailyItem being reported
        user_display_name: User's display name
        
    Returns:
        True if comment was added successfully
    """
    client = jira_service.get_jira_client(team_key)
    if not client:
        return False
    
    # Build comment body
    section_label = "Вчера" if item.section == "yesterday" else "Сегодня"
    intent_label = _get_intent_label(item.intent)
    
    comment_text = f"[Daily Bot] {section_label}: {intent_label}\n\n{item.raw_text}\n\n— {user_display_name}"
    
    # Convert to ADF format
    comment_body = {
        "type": "doc",
        "version": 1,
        "content": [
            {
                "type": "paragraph",
                "content": [
                    {"type": "text", "text": f"[Daily Bot] {section_label}: ", "marks": [{"type": "strong"}]},
                    {"type": "text", "text": intent_label},
                ]
            },
            {
                "type": "paragraph",
                "content": [
                    {"type": "text", "text": item.raw_text}
                ]
            },
            {
                "type": "paragraph",
                "content": [
                    {"type": "text", "text": f"— {user_display_name}", "marks": [{"type": "em"}]}
                ]
            }
        ]
    }
    
    try:
        client.add_comment(issue_key, comment_body)
        logger.info("Added daily comment to %s", issue_key)
        return True
    except Exception as e:
        logger.error("Failed to add comment to %s: %s", issue_key, e)
        return False


def add_blocker_comment(
    jira_service: JiraIntegrationService,
    team_key: str,
    issue_key: str,
    blocker: BlockerInfo,
    user_display_name: str,
) -> bool:
    """Add a blocker comment to a Jira issue.
    
    Args:
        jira_service: JiraIntegrationService instance
        team_key: Team identifier
        issue_key: Jira issue key
        blocker: BlockerInfo being reported
        user_display_name: User's display name
        
    Returns:
        True if comment was added successfully
    """
    client = jira_service.get_jira_client(team_key)
    if not client:
        return False
    
    severity_emoji = _get_severity_emoji(blocker.severity)
    
    comment_body = {
        "type": "doc",
        "version": 1,
        "content": [
            {
                "type": "paragraph",
                "content": [
                    {"type": "text", "text": f"🚧 Blocker: ", "marks": [{"type": "strong"}]},
                    {"type": "text", "text": f"{severity_emoji} {blocker.severity.value.upper()}"},
                ]
            },
            {
                "type": "paragraph",
                "content": [
                    {"type": "text", "text": blocker.description}
                ]
            },
            {
                "type": "paragraph",
                "content": [
                    {"type": "text", "text": f"Reported by: {user_display_name}", "marks": [{"type": "em"}]}
                ]
            }
        ]
    }
    
    try:
        client.add_comment(issue_key, comment_body)
        logger.info("Added blocker comment to %s", issue_key)
        return True
    except Exception as e:
        logger.error("Failed to add blocker comment to %s: %s", issue_key, e)
        return False


# =============================================================================
# Helper Functions
# =============================================================================

def _generate_summary(item: DailyItem) -> str:
    """Generate issue summary from daily item."""
    prefix = "[Daily]"
    
    # Use explicit key if available
    if item.explicit_key:
        prefix = f"[Daily] {item.explicit_key}"
    
    # Clean up raw text for summary
    text = item.raw_text.strip()
    if len(text) > 100:
        text = text[:97] + "..."
    
    # Add intent context
    intent_suffix = ""
    if item.intent == TaskIntent.COMPLETED:
        intent_suffix = " (завершено)"
    elif item.intent == TaskIntent.IN_REVIEW:
        intent_suffix = " (на ревью)"
    elif item.intent == TaskIntent.WILL_START:
        intent_suffix = " (план)"
    
    return f"{prefix} {text}{intent_suffix}"


def _build_description_adf(
    item: DailyItem,
    user_display_name: str,
    user_tg_username: Optional[str],
) -> Dict:
    """Build Atlassian Document Format description for issue."""
    tg_info = f" (TG: @{user_tg_username})" if user_tg_username else ""
    section_label = "Вчера" if item.section == "yesterday" else "Сегодня" if item.section == "today" else "Блокер"
    
    return {
        "type": "doc",
        "version": 1,
        "content": [
            {
                "type": "paragraph",
                "content": [
                    {"type": "text", "text": "📥 Источник: ", "marks": [{"type": "strong"}]},
                    {"type": "text", "text": "Daily Bot"},
                ]
            },
            {
                "type": "paragraph",
                "content": [
                    {"type": "text", "text": "📅 Дата: ", "marks": [{"type": "strong"}]},
                    {"type": "text", "text": str(date.today())},
                ]
            },
            {
                "type": "paragraph",
                "content": [
                    {"type": "text", "text": "👤 Автор: ", "marks": [{"type": "strong"}]},
                    {"type": "text", "text": f"{user_display_name}{tg_info}"},
                ]
            },
            {
                "type": "paragraph",
                "content": [
                    {"type": "text", "text": "📝 Контекст: ", "marks": [{"type": "strong"}]},
                    {"type": "text", "text": section_label},
                ]
            },
            {
                "type": "rule"
            },
            {
                "type": "paragraph",
                "content": [
                    {"type": "text", "text": "💬 Описание:", "marks": [{"type": "strong"}]},
                ]
            },
            {
                "type": "paragraph",
                "content": [
                    {"type": "text", "text": item.raw_text},
                ]
            },
        ]
    }


def _build_blocker_description_adf(
    blocker: BlockerInfo,
    user_display_name: str,
    user_tg_username: Optional[str],
) -> Dict:
    """Build Atlassian Document Format description for blocker issue."""
    tg_info = f" (TG: @{user_tg_username})" if user_tg_username else ""
    severity_emoji = _get_severity_emoji(blocker.severity)
    
    content = [
        {
            "type": "paragraph",
            "content": [
                {"type": "text", "text": "🚧 Blocker from Daily Report", "marks": [{"type": "strong"}]},
            ]
        },
        {
            "type": "paragraph",
            "content": [
                {"type": "text", "text": "📅 Дата: ", "marks": [{"type": "strong"}]},
                {"type": "text", "text": str(date.today())},
            ]
        },
        {
            "type": "paragraph",
            "content": [
                {"type": "text", "text": "👤 Автор: ", "marks": [{"type": "strong"}]},
                {"type": "text", "text": f"{user_display_name}{tg_info}"},
            ]
        },
        {
            "type": "paragraph",
            "content": [
                {"type": "text", "text": f"{severity_emoji} Критичность: ", "marks": [{"type": "strong"}]},
                {"type": "text", "text": blocker.severity.value.upper()},
            ]
        },
        {
            "type": "paragraph",
            "content": [
                {"type": "text", "text": "📁 Тип: ", "marks": [{"type": "strong"}]},
                {"type": "text", "text": blocker.blocker_type.value},
            ]
        },
        {
            "type": "rule"
        },
        {
            "type": "paragraph",
            "content": [
                {"type": "text", "text": "💬 Описание:", "marks": [{"type": "strong"}]},
            ]
        },
        {
            "type": "paragraph",
            "content": [
                {"type": "text", "text": blocker.description},
            ]
        },
    ]
    
    # Add related task if present
    if blocker.related_task_key:
        content.append({
            "type": "paragraph",
            "content": [
                {"type": "text", "text": "🔗 Связанная задача: ", "marks": [{"type": "strong"}]},
                {"type": "text", "text": blocker.related_task_key},
            ]
        })
    
    return {
        "type": "doc",
        "version": 1,
        "content": content,
    }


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


def _get_severity_emoji(severity: BlockerSeverity) -> str:
    """Get emoji for blocker severity."""
    if severity == BlockerSeverity.CRITICAL:
        return "🔴"
    elif severity == BlockerSeverity.HIGH:
        return "🟠"
    elif severity == BlockerSeverity.MEDIUM:
        return "🟡"
    else:
        return "🟢"


def _severity_to_priority(severity: BlockerSeverity) -> Optional[str]:
    """Convert blocker severity to Jira priority name."""
    mapping = {
        BlockerSeverity.CRITICAL: "Highest",
        BlockerSeverity.HIGH: "High",
        BlockerSeverity.MEDIUM: "Medium",
        BlockerSeverity.LOW: "Low",
    }
    return mapping.get(severity)


__all__ = [
    "create_backlog_issue",
    "create_blocker_issue",
    "add_daily_comment",
    "add_blocker_comment",
]
