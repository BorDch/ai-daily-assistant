"""Domain Value Objects - Immutable objects defined by their attributes."""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Optional


class Role(str, Enum):
    """Team member roles."""
    TEAMLEAD = "teamlead"
    DEV = "dev"
    QA = "qa"
    PM = "pm"
    
    @classmethod
    def from_string(cls, value: str) -> "Role":
        try:
            return cls(value.lower())
        except ValueError:
            return cls.DEV  # Default


class MemberStatus(str, Enum):
    """Team member status."""
    ACTIVE = "active"
    INACTIVE = "inactive"
    ON_LEAVE = "on_leave"


class ParseStatus(str, Enum):
    """Daily report parse status."""
    VALID = "valid"
    HEURISTIC = "heuristic"
    INVALID = "invalid"


class BlockerSeverity(str, Enum):
    """Blocker severity levels."""
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass(frozen=True)
class JiraKey:
    """Value object for Jira issue key (e.g., NEUR-123)."""
    
    _PATTERN = re.compile(r"^[A-Z]{2,6}-\d{1,5}$")
    
    project: str
    number: int
    
    def __post_init__(self):
        if not self.project or not self.project.isupper():
            raise ValueError(f"Invalid project key: {self.project}")
        if self.number < 1:
            raise ValueError(f"Invalid issue number: {self.number}")
    
    @classmethod
    def from_string(cls, key: str) -> Optional["JiraKey"]:
        """Parse a Jira key string like 'NEUR-123'."""
        if not key or not cls._PATTERN.match(key.upper()):
            return None
        parts = key.upper().split("-")
        return cls(project=parts[0], number=int(parts[1]))
    
    @classmethod
    def extract_from_text(cls, text: str) -> list["JiraKey"]:
        """Extract all Jira keys from text."""
        pattern = re.compile(r"\b([A-Z]{2,6}-\d{1,5})\b")
        matches = pattern.findall(text.upper())
        keys = []
        for match in matches:
            key = cls.from_string(match)
            if key:
                keys.append(key)
        return keys
    
    def __str__(self) -> str:
        return f"{self.project}-{self.number}"
    
    def __eq__(self, other) -> bool:
        if isinstance(other, JiraKey):
            return self.project == other.project and self.number == other.number
        if isinstance(other, str):
            other_key = JiraKey.from_string(other)
            return other_key is not None and self == other_key
        return False
    
    def __hash__(self) -> int:
        return hash((self.project, self.number))


@dataclass(frozen=True)
class Confidence:
    """Value object for confidence scores (0.0 to 1.0)."""
    
    value: float
    
    def __post_init__(self):
        if not 0.0 <= self.value <= 1.0:
            object.__setattr__(self, 'value', max(0.0, min(1.0, self.value)))
    
    @property
    def percentage(self) -> int:
        return int(self.value * 100)
    
    @property
    def is_high(self) -> bool:
        return self.value >= 0.65
    
    @property
    def is_valid(self) -> bool:
        return self.value >= 0.8
    
    def __str__(self) -> str:
        return f"{self.percentage}%"
    
    def __float__(self) -> float:
        return self.value
    
    def __gt__(self, other) -> bool:
        if isinstance(other, Confidence):
            return self.value > other.value
        return self.value > float(other)
    
    def __ge__(self, other) -> bool:
        if isinstance(other, Confidence):
            return self.value >= other.value
        return self.value >= float(other)


@dataclass(frozen=True)
class UserId:
    """Value object for user identifier."""
    value: str
    
    def __post_init__(self):
        if not self.value:
            raise ValueError("UserId cannot be empty")
    
    def __str__(self) -> str:
        return self.value
    
    def __eq__(self, other) -> bool:
        if isinstance(other, UserId):
            return self.value == other.value
        if isinstance(other, str):
            return self.value == other
        return False
    
    def __hash__(self) -> int:
        return hash(self.value)


@dataclass(frozen=True)
class TeamId:
    """Value object for team identifier."""
    value: str
    
    def __post_init__(self):
        if not self.value:
            raise ValueError("TeamId cannot be empty")
    
    def __str__(self) -> str:
        return self.value
    
    def __eq__(self, other) -> bool:
        if isinstance(other, TeamId):
            return self.value == other.value
        if isinstance(other, str):
            return self.value == other
        return False
    
    def __hash__(self) -> int:
        return hash(self.value)


__all__ = [
    "Role",
    "MemberStatus",
    "ParseStatus",
    "BlockerSeverity",
    "JiraKey",
    "Confidence",
    "UserId",
    "TeamId",
]
