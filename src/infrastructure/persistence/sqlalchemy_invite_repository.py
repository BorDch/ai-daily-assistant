"""SQLAlchemy Invite Repository - Implements IInviteRepository."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from src.domain.entities.invite import Invite
from src.domain.ports.repositories import IInviteRepository
from src.domain.value_objects import Role, UserId, TeamId

from db.repositories import InviteRepository as DBInviteRepository, TeamRepository as DBTeamRepository
from db.session import session_scope


class SQLAlchemyInviteRepository(IInviteRepository):
    """SQLAlchemy implementation of IInviteRepository."""
    
    def __init__(self, session_local):
        self.session_local = session_local
    
    def get_by_token(self, token: str) -> Optional[Invite]:
        """Get invite by token."""
        with session_scope(self.session_local) as session:
            invite_repo = DBInviteRepository(session)
            team_repo = DBTeamRepository(session)
            
            db_invite = invite_repo.get_by_token(token)
            if not db_invite:
                return None
            
            # Get team key
            db_team = team_repo.get_by_id(db_invite.team_id)
            team_key = db_team.team_key if db_team else str(db_invite.team_id)
            
            return self._to_domain(db_invite, team_key)
    
    def get_active_for_team(self, team_id: str, role: Optional[str] = None) -> Optional[Invite]:
        """Get active invite for a team."""
        with session_scope(self.session_local) as session:
            invite_repo = DBInviteRepository(session)
            team_repo = DBTeamRepository(session)
            
            db_team = team_repo.get_by_key(team_id)
            if not db_team:
                return None
            
            candidates = invite_repo.list_active_for_team(db_team.id, role=role)
            if not candidates:
                return None
            
            # Get most recent
            candidates.sort(key=lambda x: x.created_at, reverse=True)
            return self._to_domain(candidates[0], team_id)
    
    def save(self, invite: Invite) -> None:
        """Save an invite."""
        with session_scope(self.session_local) as session:
            invite_repo = DBInviteRepository(session)
            team_repo = DBTeamRepository(session)
            
            db_team = team_repo.get_by_key(str(invite.team_id))
            if not db_team:
                return
            
            invite_repo.create_invite(
                token=invite.token,
                team_id=db_team.id,
                created_by=str(invite.created_by),
                expires_at=invite.expires_at,
                max_uses=invite.max_uses,
                default_role=invite.default_role.value,
            )
    
    def delete(self, token: str) -> bool:
        """Delete/revoke an invite."""
        with session_scope(self.session_local) as session:
            invite_repo = DBInviteRepository(session)
            return invite_repo.delete(token)
    
    def _to_domain(self, db_invite, team_key: str) -> Invite:
        """Convert DB model to domain entity."""
        expires_at = db_invite.expires_at
        if expires_at and expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        
        return Invite(
            token=db_invite.token,
            team_id=TeamId(team_key),
            created_by=UserId(db_invite.created_by),
            default_role=Role.from_string(db_invite.default_role),
            created_at=db_invite.created_at.replace(tzinfo=timezone.utc) if db_invite.created_at else datetime.now(timezone.utc),
            expires_at=expires_at,
            max_uses=db_invite.max_uses,
            used_count=db_invite.used_count,
        )


__all__ = ["SQLAlchemyInviteRepository"]
