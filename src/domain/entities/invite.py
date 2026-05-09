"""Invite domain entity."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from src.domain.value_objects import Role, TeamId, UserId


@dataclass
class Invite:
    """Invite link entity."""
    
    token: str
    team_id: TeamId
    created_by: UserId
    default_role: Role = Role.DEV
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: Optional[datetime] = None
    max_uses: int = 999999
    used_count: int = 0
    
    @classmethod
    def create(
        cls,
        token: str,
        team_id: str,
        created_by: str,
        default_role: str = "dev",
        max_uses: int = 999999,
    ) -> "Invite":
        return cls(
            token=token,
            team_id=TeamId(team_id),
            created_by=UserId(created_by),
            default_role=Role.from_string(default_role),
            max_uses=max_uses,
        )
    
    @property
    def is_expired(self) -> bool:
        if self.expires_at is None:
            return False
        return datetime.now(timezone.utc) >= self.expires_at
    
    @property
    def is_exhausted(self) -> bool:
        return self.used_count >= self.max_uses
    
    @property
    def is_valid(self) -> bool:
        return not self.is_expired and not self.is_exhausted
    
    def use(self) -> bool:
        """Use the invite. Returns False if invalid."""
        if not self.is_valid:
            return False
        self.used_count += 1
        return True


__all__ = ["Invite"]
