from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Dict, List, Optional


@dataclass
class Task:
    """Represents a single task coming from a daily report."""

    title: str
    task_id: Optional[str]
    status: str


@dataclass
class Blocker:
    """Represents a blocking issue the user mentioned."""

    description: str
    related_task: Optional[str]
    severity: str


@dataclass
class ParseResult:
    """Unified parsed output for yesterday/today tasks and blockers."""

    tasks_yesterday: List[Task]
    tasks_today: List[Task]
    blockers: List[Blocker]
    confidence: float
    parse_status: str

    def to_dict(self) -> Dict:
        return {
            "tasks_yesterday": [asdict(t) for t in self.tasks_yesterday],
            "tasks_today": [asdict(t) for t in self.tasks_today],
            "blockers": [asdict(b) for b in self.blockers],
            "confidence": round(self.confidence, 2),
            "parse_status": self.parse_status,
        }


@dataclass
class ParserConfig:
    """Tuning parameters for heuristic confidence calculation."""

    min_tokens: int = 3
    short_text_penalty: float = 0.3
    section_bonus: float = 0.25
    task_bonus: float = 0.1
    blocker_bonus: float = 0.05
    max_confidence: float = 0.99
    valid_threshold: float = 0.8


__all__ = ["Task", "Blocker", "ParseResult", "ParserConfig"]
