"""Gateway interfaces - abstractions for external services."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional

from src.domain.value_objects import JiraKey, Confidence


@dataclass
class JiraIssue:
    """Jira issue data transfer object."""
    key: str
    summary: str
    status: str
    assignee: Optional[str] = None
    assignee_account_id: Optional[str] = None
    priority: Optional[str] = None
    due_date: Optional[str] = None


@dataclass
class JiraUser:
    """Jira user data transfer object."""
    account_id: str
    display_name: str
    email: Optional[str] = None


@dataclass
class JiraSprint:
    """Jira sprint data transfer object."""
    id: int
    name: str
    goal: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None


@dataclass
class TaskMatch:
    """Result of matching a task to Jira."""
    report_text: str
    matched_key: Optional[JiraKey] = None
    confidence: Confidence = None
    match_type: str = "none"  # "exact", "llm", "none"
    candidates: List[JiraIssue] = None
    needs_confirmation: bool = False
    
    def __post_init__(self):
        if self.confidence is None:
            self.confidence = Confidence(0.0)
        if self.candidates is None:
            self.candidates = []


class IJiraGateway(ABC):
    """Interface for Jira API operations."""
    
    @abstractmethod
    def get_issue(self, key: str) -> Optional[JiraIssue]:
        """Get a single issue by key."""
        ...
    
    @abstractmethod
    def get_sprint_issues(self, board_id: int) -> List[JiraIssue]:
        """Get issues in the active sprint."""
        ...
    
    @abstractmethod
    def get_user_issues(self, account_id: str, project_key: str) -> List[JiraIssue]:
        """Get issues assigned to a user."""
        ...
    
    @abstractmethod
    def get_active_sprint(self, board_id: int) -> Optional[JiraSprint]:
        """Get the active sprint for a board."""
        ...
    
    @abstractmethod
    def search_users(self, query: str) -> List[JiraUser]:
        """Search for Jira users."""
        ...
    
    @abstractmethod
    def add_comment(self, issue_key: str, comment: str) -> bool:
        """Add a comment to an issue."""
        ...


class ILLMGateway(ABC):
    """Interface for LLM operations."""
    
    @abstractmethod
    def match_task_to_issues(
        self,
        task_text: str,
        candidates: List[JiraIssue],
    ) -> TaskMatch:
        """Match a task description to Jira issues using LLM."""
        ...
    
    @abstractmethod
    def parse_daily_report(self, text: str) -> dict:
        """Parse a daily report text using LLM."""
        ...
    
    @abstractmethod
    def generate_digest(self, reports: List[dict]) -> str:
        """Generate a digest from multiple reports."""
        ...


class IMessengerGateway(ABC):
    """Interface for messenger operations (Telegram, etc.)."""
    
    @abstractmethod
    def send_message(self, chat_id: int, text: str, reply_markup: Optional[dict] = None) -> bool:
        """Send a message to a chat."""
        ...
    
    @abstractmethod
    def edit_message(self, chat_id: int, message_id: int, text: str, reply_markup: Optional[dict] = None) -> bool:
        """Edit an existing message."""
        ...
    
    @abstractmethod
    def send_to_user(self, user_id: str, text: str) -> bool:
        """Send a direct message to a user."""
        ...


__all__ = [
    "JiraIssue",
    "JiraUser",
    "JiraSprint",
    "TaskMatch",
    "IJiraGateway",
    "ILLMGateway",
    "IMessengerGateway",
]
