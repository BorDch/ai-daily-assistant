"""Repository interfaces - abstractions for data persistence."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List, Optional

from src.domain.entities.team import Team, TeamMember
from src.domain.entities.daily_report import DailyReport
from src.domain.entities.invite import Invite


class ITeamRepository(ABC):
    """Interface for team persistence operations."""
    
    @abstractmethod
    def get_by_id(self, team_id: str) -> Optional[Team]:
        """Get team by ID."""
        ...
    
    @abstractmethod
    def get_by_member(self, user_id: str) -> List[Team]:
        """Get all teams where user is a member."""
        ...
    
    @abstractmethod
    def save(self, team: Team) -> None:
        """Save or update a team."""
        ...
    
    @abstractmethod
    def delete(self, team_id: str) -> bool:
        """Delete a team."""
        ...


class IReportRepository(ABC):
    """Interface for daily report persistence operations."""
    
    @abstractmethod
    def get_by_id(self, report_id: str) -> Optional[DailyReport]:
        """Get report by ID."""
        ...
    
    @abstractmethod
    def get_by_user(self, user_id: str, limit: int = 10) -> List[DailyReport]:
        """Get recent reports by user."""
        ...
    
    @abstractmethod
    def get_by_team(self, team_id: str, limit: int = 50) -> List[DailyReport]:
        """Get recent reports for a team."""
        ...
    
    @abstractmethod
    def get_today_by_team(self, team_id: str) -> List[DailyReport]:
        """Get today's reports for a team."""
        ...
    
    @abstractmethod
    def save(self, report: DailyReport) -> None:
        """Save a daily report."""
        ...


class IInviteRepository(ABC):
    """Interface for invite persistence operations."""
    
    @abstractmethod
    def get_by_token(self, token: str) -> Optional[Invite]:
        """Get invite by token."""
        ...
    
    @abstractmethod
    def get_active_for_team(self, team_id: str, role: Optional[str] = None) -> Optional[Invite]:
        """Get active invite for a team."""
        ...
    
    @abstractmethod
    def save(self, invite: Invite) -> None:
        """Save an invite."""
        ...
    
    @abstractmethod
    def delete(self, token: str) -> bool:
        """Delete/revoke an invite."""
        ...


__all__ = ["ITeamRepository", "IReportRepository", "IInviteRepository"]
