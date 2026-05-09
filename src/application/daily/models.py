"""Data models for Daily Report processing with Jira integration.

Based on specs/daily_report_jira_spec.md
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional


# =============================================================================
# Task Intent Detection
# =============================================================================

class TaskIntent(Enum):
    """Intent detected from task description text."""
    COMPLETED = "completed"        # закончил, готово, сделал, закрыл
    IN_REVIEW = "in_review"        # ревью, на проверку, PR
    IN_PROGRESS = "in_progress"    # работал, продолжил, делал
    WILL_START = "will_start"      # начну, буду делать
    WILL_CONTINUE = "will_continue"  # продолжу
    WILL_FINISH = "will_finish"    # закончу, доделаю
    UNKNOWN = "unknown"


# Intent markers for detection
INTENT_MARKERS: Dict[TaskIntent, List[str]] = {
    TaskIntent.COMPLETED: [
        "закончил", "готово", "сделал", "закрыл", "завершил", 
        "finished", "done", "completed", "выполнил", "доделал",
        "закончила", "сделала", "закрыла", "завершила", "выполнила",
    ],
    TaskIntent.IN_REVIEW: [
        "ревью", "review", "на проверку", "pr", "pull request",
        "отправил на ревью", "код ревью", "отдал на ревью",
        "отправила на ревью", "отдала на ревью",
    ],
    TaskIntent.IN_PROGRESS: [
        "работал", "продолжил", "делал", "занимался",
        "работала", "продолжила", "делала", "занималась",
    ],
    TaskIntent.WILL_START: [
        "начну", "буду делать", "планирую", "возьму",
        "start", "begin", "приступлю", "возьмусь",
    ],
    TaskIntent.WILL_CONTINUE: [
        "продолжу", "continue", "буду продолжать", "дальше",
    ],
    TaskIntent.WILL_FINISH: [
        "закончу", "доделаю", "завершу", "finish",
    ],
}


# =============================================================================
# Jira Lookup Results
# =============================================================================

class JiraLookupStatus(Enum):
    """Status of Jira issue lookup."""
    MATCHED = "matched"              # Issue found
    NOT_FOUND = "not_found"          # Issue doesn't exist
    WRONG_PROJECT = "wrong_project"  # Key from different project
    AMBIGUOUS = "ambiguous"          # Multiple candidates, need selection
    FORBIDDEN = "forbidden"          # 403 - no access
    OUT_OF_SPRINT = "out_of_sprint"  # Found but not in current sprint


class RiskType(Enum):
    """Types of risks detected during daily processing."""
    STATUS_MISMATCH = "status_mismatch"    # User says done, Jira says not done
    WRONG_ASSIGNEE = "wrong_assignee"      # Task assigned to someone else
    OUT_OF_SPRINT = "out_of_sprint"        # Working on task not in sprint
    OVERDUE = "overdue"                    # Task is past due date
    NOT_FOUND = "not_found"                # Task not found in Jira


@dataclass
class Risk:
    """A risk detected during daily report processing."""
    risk_type: RiskType
    issue_key: Optional[str]
    description: str
    severity: str = "medium"  # low, medium, high


@dataclass
class JiraIssueInfo:
    """Information about a Jira issue."""
    key: str
    summary: str
    status: str
    status_category: str  # "new", "indeterminate", "done"
    assignee_id: Optional[str] = None
    assignee_name: Optional[str] = None
    sprint_id: Optional[int] = None
    sprint_name: Optional[str] = None
    due_date: Optional[str] = None
    priority: Optional[str] = None


@dataclass
class JiraLookupResult:
    """Result of looking up a task in Jira."""
    status: JiraLookupStatus
    issue: Optional[JiraIssueInfo] = None
    candidates: List[JiraIssueInfo] = field(default_factory=list)
    risks: List[Risk] = field(default_factory=list)
    reason: str = ""  # Human-readable explanation


# =============================================================================
# Blocker Classification
# =============================================================================

class BlockerType(Enum):
    """Type of blocker."""
    INFRASTRUCTURE = "infrastructure"  # стенд, сервер, CI/CD, deploy
    DEPENDENCY = "dependency"          # жду от коллеги, API, другую задачу
    EXTERNAL = "external"              # доступы, AWS, third-party
    TECHNICAL = "technical"            # баг, не работает, ошибка
    UNCLEAR = "unclear"                # непонятно что


class BlockerSeverity(Enum):
    """Severity of a blocker."""
    CRITICAL = "critical"  # упал, не работает, 5xx, критично
    HIGH = "high"          # блокирует работу, жду, нет доступа
    MEDIUM = "medium"      # мешает, но можно обойти
    LOW = "low"            # пожелание, не срочно


# Severity detection keywords
SEVERITY_KEYWORDS: Dict[BlockerSeverity, List[str]] = {
    BlockerSeverity.CRITICAL: [
        "упал", "не работает", "критично", "502", "500", 
        "503", "crash", "down", "недоступен", "сломался",
        "не запускается", "падает", "ошибка 5",
    ],
    BlockerSeverity.HIGH: [
        "жду", "нет доступа", "blocked", "блокирует", 
        "не могу продолжить", "остановлен", "заблокирован",
        "нужен доступ", "требуется",
    ],
    BlockerSeverity.MEDIUM: [
        "мешает", "неудобно", "замедляет", "затрудняет",
    ],
}

# Blocker type detection keywords
BLOCKER_TYPE_KEYWORDS: Dict[BlockerType, List[str]] = {
    BlockerType.INFRASTRUCTURE: [
        "стенд", "сервер", "deploy", "ci/cd", "ci", "cd",
        "pipeline", "jenkins", "docker", "kubernetes", "k8s",
        "деплой", "сборка", "билд", "build",
    ],
    BlockerType.DEPENDENCY: [
        "жду", "ревью", "от коллеги", "от команды", "api",
        "интеграция", "зависимость", "ожидаю", "нужен ответ",
    ],
    BlockerType.EXTERNAL: [
        "aws", "azure", "gcp", "cloud", "доступ", "vpn",
        "права", "permission", "третья сторона", "внешний",
        "сертификат", "лицензия",
    ],
    BlockerType.TECHNICAL: [
        "баг", "bug", "ошибка", "error", "exception",
        "не работает", "сломано", "broken",
    ],
}


@dataclass
class BlockerInfo:
    """Parsed blocker information."""
    description: str
    severity: BlockerSeverity
    blocker_type: BlockerType
    related_task_key: Optional[str] = None
    needs_escalation: bool = False
    jira_ticket_created: Optional[str] = None


# =============================================================================
# Daily Item (parsed from report)
# =============================================================================

@dataclass
class DailyItem:
    """A single item from a daily report."""
    raw_text: str
    section: str  # "yesterday", "today", "blocker"
    explicit_key: Optional[str] = None  # Jira key if mentioned (e.g., "NEUR-42")
    intent: TaskIntent = TaskIntent.UNKNOWN
    
    # Filled after Jira lookup
    lookup_result: Optional[JiraLookupResult] = None


# =============================================================================
# Processing Result
# =============================================================================

@dataclass
class ActionTaken:
    """An action that was taken by the system."""
    action_type: str  # "comment_added", "blocker_escalated", etc.
    issue_key: Optional[str]
    description: str


@dataclass
class ActionSuggested:
    """An action suggested to the user (shown as button)."""
    action_id: str  # Unique ID for callback
    action_type: str  # "create_backlog", "add_to_sprint", "close_issue", etc.
    label: str  # Button text
    issue_key: Optional[str] = None
    item_index: Optional[int] = None


@dataclass
class DailyProcessingResult:
    """Complete result of processing a daily report."""
    items: List[DailyItem]
    actions_taken: List[ActionTaken] = field(default_factory=list)
    actions_suggested: List[ActionSuggested] = field(default_factory=list)
    all_risks: List[Risk] = field(default_factory=list)
    blockers: List[BlockerInfo] = field(default_factory=list)
    
    # Summary stats
    total_tasks: int = 0
    matched_tasks: int = 0
    not_found_tasks: int = 0
    
    def has_issues(self) -> bool:
        """Check if there are any issues requiring attention."""
        return bool(self.all_risks or self.not_found_tasks > 0 or 
                    any(b.needs_escalation for b in self.blockers))


# =============================================================================
# Team Jira Policy
# =============================================================================

@dataclass
class TeamJiraPolicy:
    """Configurable policies for Jira integration."""
    # Task creation
    create_missing_tasks: bool = False         # Auto-create tasks not found in Jira
    create_blocker_tickets: bool = True        # Create tickets for blockers
    
    # Status management
    auto_transition_status: bool = False       # Auto-change status in Jira
    warn_status_mismatch: bool = True          # Warn about status conflicts
    
    # Sprint management
    allow_dev_add_to_sprint: bool = False      # Allow devs to add tasks to sprint
    warn_out_of_sprint: bool = True            # Warn about work outside sprint
    
    # Escalation
    escalate_blockers_severity: str = "high"   # Minimum severity to escalate
    escalate_overdue: bool = True              # Escalate overdue tasks


__all__ = [
    "TaskIntent",
    "INTENT_MARKERS",
    "JiraLookupStatus",
    "RiskType",
    "Risk",
    "JiraIssueInfo",
    "JiraLookupResult",
    "BlockerType",
    "BlockerSeverity",
    "SEVERITY_KEYWORDS",
    "BLOCKER_TYPE_KEYWORDS",
    "BlockerInfo",
    "DailyItem",
    "ActionTaken",
    "ActionSuggested",
    "DailyProcessingResult",
    "TeamJiraPolicy",
]
