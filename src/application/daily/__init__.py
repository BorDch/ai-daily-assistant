"""Daily report processing module.

Contains:
- models: Data models for daily report processing
- intent_detector: Intent detection from task text
- jira_lookup: Enhanced Jira lookup with sprint/assignee checks
- processor: Main daily report processor
- pipeline: Legacy pipeline (for backward compatibility)
"""
from src.application.daily.models import (
    TaskIntent,
    INTENT_MARKERS,
    JiraLookupStatus,
    RiskType,
    Risk,
    JiraIssueInfo,
    JiraLookupResult,
    BlockerType,
    BlockerSeverity,
    BlockerInfo,
    DailyItem,
    ActionTaken,
    ActionSuggested,
    DailyProcessingResult,
    TeamJiraPolicy,
)
from src.application.daily.intent_detector import (
    detect_intent,
    extract_jira_keys,
    detect_blocker_severity,
    detect_blocker_type,
    parse_blocker,
    analyze_missing_key,
    check_status_mismatch,
)
from src.application.daily.jira_lookup import JiraLookupService
from src.application.daily.jira_actions import (
    create_backlog_issue,
    create_blocker_issue,
    add_daily_comment,
    add_blocker_comment,
)
from src.application.daily.processor import (
    DailyReportProcessor,
    format_processing_result,
)

__all__ = [
    # Models
    "TaskIntent",
    "INTENT_MARKERS",
    "JiraLookupStatus",
    "RiskType",
    "Risk",
    "JiraIssueInfo",
    "JiraLookupResult",
    "BlockerType",
    "BlockerSeverity",
    "BlockerInfo",
    "DailyItem",
    "ActionTaken",
    "ActionSuggested",
    "DailyProcessingResult",
    "TeamJiraPolicy",
    # Intent detection
    "detect_intent",
    "extract_jira_keys",
    "detect_blocker_severity",
    "detect_blocker_type",
    "parse_blocker",
    "analyze_missing_key",
    "check_status_mismatch",
    # Jira lookup
    "JiraLookupService",
    # Jira actions
    "create_backlog_issue",
    "create_blocker_issue",
    "add_daily_comment",
    "add_blocker_comment",
    # Processor
    "DailyReportProcessor",
    "format_processing_result",
]
