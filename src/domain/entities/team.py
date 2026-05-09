"""Team and TeamMember domain entities."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional

from src.domain.value_objects import Role, MemberStatus, UserId, TeamId


@dataclass
class TeamMember:
    """Team member entity."""
    
    user_id: UserId
    role: Role
    status: MemberStatus = MemberStatus.ACTIVE
    should_report: bool = True
    display_name: Optional[str] = None
    jira_account_id: Optional[str] = None
    jira_display_name: Optional[str] = None
    last_report_at: Optional[datetime] = None
    
    @classmethod
    def create(
        cls,
        user_id: str,
        role: str = "dev",
        should_report: bool = True,
    ) -> "TeamMember":
        return cls(
            user_id=UserId(user_id) if isinstance(user_id, str) else user_id,
            role=Role.from_string(role) if isinstance(role, str) else role,
            should_report=should_report,
        )
    
    def get_display_name(self) -> str:
        """Get best available display name."""
        return self.display_name or self.jira_display_name or str(self.user_id)
    
    def update_last_report(self) -> None:
        """Mark that member submitted a report now."""
        self.last_report_at = datetime.now(timezone.utc)
    
    def link_jira(self, account_id: str, display_name: str) -> None:
        """Link Jira account to this member."""
        self.jira_account_id = account_id
        self.jira_display_name = display_name
    
    def unlink_jira(self) -> None:
        """Unlink Jira account from this member."""
        self.jira_account_id = None
        self.jira_display_name = None
    
    @property
    def is_teamlead(self) -> bool:
        return self.role == Role.TEAMLEAD
    
    @property
    def is_active(self) -> bool:
        return self.status == MemberStatus.ACTIVE


# Poll days bitmask constants
MONDAY = 1
TUESDAY = 2
WEDNESDAY = 4
THURSDAY = 8
FRIDAY = 16
SATURDAY = 32
SUNDAY = 64
WEEKDAYS = MONDAY | TUESDAY | WEDNESDAY | THURSDAY | FRIDAY  # 31
ALL_DAYS = WEEKDAYS | SATURDAY | SUNDAY  # 127


@dataclass
class Team:
    """Team aggregate root entity."""
    
    team_id: TeamId
    name: str
    members: List[TeamMember] = field(default_factory=list)
    daily_time: str = "10:00"
    timezone: str = "Europe/Moscow"
    poll_days: int = WEEKDAYS  # Bitmask for days of week (default Mon-Fri)
    poll_enabled: bool = True  # Master switch for polls
    jira_project_key: Optional[str] = None
    jira_board_id: Optional[int] = None
    
    @classmethod
    def create(cls, team_id: str, name: str, lead_id: str) -> "Team":
        """Factory method to create a new team with a lead."""
        team = cls(
            team_id=TeamId(team_id) if isinstance(team_id, str) else team_id,
            name=name,
        )
        team.add_member(lead_id, Role.TEAMLEAD)
        return team
    
    def get_member(self, user_id: str) -> Optional[TeamMember]:
        """Find member by user ID."""
        target = UserId(user_id) if isinstance(user_id, str) else user_id
        for member in self.members:
            if member.user_id == target:
                return member
        return None
    
    def add_member(self, user_id: str, role: Role = Role.DEV) -> TeamMember:
        """Add a new member to the team."""
        existing = self.get_member(user_id)
        if existing:
            return existing
        
        member = TeamMember.create(user_id, role.value)
        self.members.append(member)
        return member
    
    def remove_member(self, user_id: str) -> bool:
        """Remove a member from the team. Cannot remove teamlead."""
        member = self.get_member(user_id)
        if not member:
            return False
        if member.is_teamlead:
            return False  # Cannot remove teamlead
        self.members.remove(member)
        return True
    
    def get_teamlead(self) -> Optional[TeamMember]:
        """Get the team lead."""
        for member in self.members:
            if member.is_teamlead:
                return member
        return None
    
    def get_active_reporters(self) -> List[TeamMember]:
        """Get members who should report."""
        return [m for m in self.members if m.should_report and m.is_active]
    
    def set_daily_time(self, time_str: str) -> None:
        """Set daily poll time (HH:MM format)."""
        self.daily_time = time_str
    
    def set_timezone(self, tz: str) -> None:
        """Set team timezone."""
        self.timezone = tz
    
    def set_poll_days(self, days_bitmask: int) -> None:
        """Set poll days bitmask."""
        self.poll_days = days_bitmask
    
    def set_poll_enabled(self, enabled: bool) -> None:
        """Enable or disable polls."""
        self.poll_enabled = enabled
    
    def is_poll_day(self, weekday: int) -> bool:
        """Check if given weekday (0=Mon, 6=Sun) is a poll day."""
        day_bit = 1 << weekday
        return bool(self.poll_days & day_bit)
    
    def get_poll_days_list(self) -> List[int]:
        """Get list of weekdays (0=Mon, 6=Sun) when polls are active."""
        return [i for i in range(7) if self.poll_days & (1 << i)]
    
    def configure_jira(self, project_key: str, board_id: Optional[int] = None) -> None:
        """Configure Jira integration for the team."""
        self.jira_project_key = project_key
        self.jira_board_id = board_id
    
    @property
    def has_jira(self) -> bool:
        return self.jira_project_key is not None


__all__ = [
    "Team", "TeamMember",
    "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY",
    "WEEKDAYS", "ALL_DAYS",
]
