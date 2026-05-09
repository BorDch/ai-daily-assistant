"""Daily Report domain entities."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional
from uuid import uuid4

from src.domain.value_objects import (
    BlockerSeverity,
    Confidence,
    JiraKey,
    ParseStatus,
    UserId,
    TeamId,
)


@dataclass
class Task:
    """A task mentioned in a daily report."""
    
    title: str
    jira_key: Optional[JiraKey] = None
    status: str = "in_progress"
    
    @classmethod
    def create(cls, title: str, task_id: Optional[str] = None, status: str = "in_progress") -> "Task":
        jira_key = JiraKey.from_string(task_id) if task_id else None
        return cls(title=title, jira_key=jira_key, status=status)
    
    @property
    def task_id(self) -> Optional[str]:
        """Backward compatibility: return Jira key as string."""
        return str(self.jira_key) if self.jira_key else None
    
    def link_to_jira(self, key: JiraKey) -> None:
        """Link this task to a Jira issue."""
        self.jira_key = key
    
    @property
    def is_linked(self) -> bool:
        return self.jira_key is not None


@dataclass
class Blocker:
    """A blocker mentioned in a daily report."""
    
    description: str
    related_task: Optional[JiraKey] = None
    severity: BlockerSeverity = BlockerSeverity.MEDIUM
    
    @classmethod
    def create(
        cls,
        description: str,
        related_task: Optional[str] = None,
        severity: str = "medium",
    ) -> "Blocker":
        jira_key = JiraKey.from_string(related_task) if related_task else None
        sev = BlockerSeverity(severity.lower()) if severity else BlockerSeverity.MEDIUM
        return cls(description=description, related_task=jira_key, severity=sev)
    
    @property
    def is_critical(self) -> bool:
        return self.severity == BlockerSeverity.CRITICAL


@dataclass
class DailyReport:
    """Daily report aggregate root."""
    
    id: str = field(default_factory=lambda: str(uuid4()))
    user_id: UserId = field(default_factory=lambda: UserId("unknown"))
    team_id: TeamId = field(default_factory=lambda: TeamId("unknown"))
    raw_text: str = ""
    tasks_yesterday: List[Task] = field(default_factory=list)
    tasks_today: List[Task] = field(default_factory=list)
    blockers: List[Blocker] = field(default_factory=list)
    confidence: Confidence = field(default_factory=lambda: Confidence(0.0))
    parse_status: ParseStatus = ParseStatus.INVALID
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    
    @classmethod
    def create(
        cls,
        user_id: str,
        team_id: str,
        raw_text: str,
        tasks_yesterday: Optional[List[Task]] = None,
        tasks_today: Optional[List[Task]] = None,
        blockers: Optional[List[Blocker]] = None,
        confidence: float = 0.0,
        parse_status: str = "invalid",
    ) -> "DailyReport":
        return cls(
            user_id=UserId(user_id),
            team_id=TeamId(team_id),
            raw_text=raw_text,
            tasks_yesterday=tasks_yesterday or [],
            tasks_today=tasks_today or [],
            blockers=blockers or [],
            confidence=Confidence(confidence),
            parse_status=ParseStatus(parse_status),
        )
    
    @property
    def all_tasks(self) -> List[Task]:
        """Get all tasks (yesterday + today)."""
        return self.tasks_yesterday + self.tasks_today
    
    @property
    def linked_jira_keys(self) -> List[JiraKey]:
        """Get all linked Jira keys."""
        keys = []
        for task in self.all_tasks:
            if task.jira_key:
                keys.append(task.jira_key)
        return keys
    
    @property
    def has_blockers(self) -> bool:
        return len(self.blockers) > 0
    
    @property
    def has_critical_blockers(self) -> bool:
        return any(b.is_critical for b in self.blockers)
    
    @property
    def is_valid(self) -> bool:
        return self.parse_status == ParseStatus.VALID
    
    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        return {
            "id": self.id,
            "user_id": str(self.user_id),
            "team_id": str(self.team_id),
            "raw_text": self.raw_text,
            "tasks_yesterday": [
                {"title": t.title, "task_id": t.task_id, "status": t.status}
                for t in self.tasks_yesterday
            ],
            "tasks_today": [
                {"title": t.title, "task_id": t.task_id, "status": t.status}
                for t in self.tasks_today
            ],
            "blockers": [
                {"description": b.description, "related_task": str(b.related_task) if b.related_task else None, "severity": b.severity.value}
                for b in self.blockers
            ],
            "confidence": float(self.confidence),
            "parse_status": self.parse_status.value,
            "created_at": self.created_at.isoformat(),
        }


__all__ = ["Task", "Blocker", "DailyReport"]
