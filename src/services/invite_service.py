from __future__ import annotations

import secrets
import string
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from sqlalchemy import select

from db.models import Team
from db.repositories import InviteRepository, TeamRepository
from db.session import session_scope


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class InviteToken:
    token: str
    team_id: str  # team_key
    created_by: str
    created_at: datetime
    expires_at: datetime
    max_uses: int
    used_count: int
    default_role: str = "dev"

    @property
    def is_expired(self) -> bool:
        return _now() >= self.expires_at

    @property
    def is_exhausted(self) -> bool:
        return self.used_count >= self.max_uses


class InviteService:
    """Хранение и выдача инвайтов через PostgreSQL репозиторий."""

    def __init__(self, SessionLocal):
        self.SessionLocal = SessionLocal
        self.lock = threading.Lock()

    def create_invite(
        self,
        team_id: str,
        created_by: str,
        default_role: str = "dev",
        expires_in_hours: int = 87600,  # ~10 years - effectively no expiration
        max_uses: int = 999999,  # Effectively unlimited uses
    ) -> InviteToken:
        with self.lock, session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            invite_repo = InviteRepository(session)

            team = team_repo.get_by_key(team_id)
            if not team:
                team = team_repo.create_team(team_key=team_id, name=team_id)

            token = self._generate_token()
            expires_at = _now() + timedelta(hours=expires_in_hours)
            role = default_role if default_role in ("dev", "qa") else "dev"

            invite = invite_repo.create_invite(
                token=token,
                team_id=team.id,
                created_by=created_by,
                expires_at=expires_at,
                max_uses=max_uses,
                default_role=role,
            )
            return self._to_token(invite, team_key=team.team_key)

    def list_active(self) -> List[InviteToken]:
        with session_scope(self.SessionLocal) as session:
            invite_repo = InviteRepository(session)
            invites = invite_repo.list_active()
            if not invites:
                return []
            team_ids = {inv.team_id for inv in invites}
            team_map = self._team_key_map(session, team_ids)
            return [self._to_token(inv, team_key=team_map.get(inv.team_id, "")) for inv in invites]

    def get_active_for_team(self, team_id: str, role: Optional[str] = None) -> Optional[InviteToken]:
        with session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            invite_repo = InviteRepository(session)

            team = team_repo.get_by_key(team_id)
            if not team:
                return None

            candidates = invite_repo.list_active_for_team(team.id, role=role)
            if not candidates:
                return None

            candidates.sort(key=lambda x: x.created_at, reverse=True)
            return self._to_token(candidates[0], team_key=team.team_key)

    def revoke(self, token: str) -> bool:
        with self.lock, session_scope(self.SessionLocal) as session:
            return InviteRepository(session).delete(token)

    def get_by_token(self, token: str, team_id: str) -> Optional[InviteToken]:
        """Get invite by token without incrementing usage count."""
        with session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            invite_repo = InviteRepository(session)

            team = team_repo.get_by_key(team_id)
            if not team:
                return None

            invite = invite_repo.get_by_token(token, for_update=False)
            if not invite:
                return None
            if invite.team_id != team.id:
                return None
            expires_at = self._ensure_aware(invite.expires_at)
            if expires_at <= _now() or invite.used_count >= invite.max_uses:
                return None

            return self._to_token(invite, team_key=team.team_key)

    def validate_and_use(self, token: str, team_id: str) -> Optional[InviteToken]:
        with self.lock, session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            invite_repo = InviteRepository(session)

            team = team_repo.get_by_key(team_id)
            if not team:
                return None

            invite = invite_repo.get_by_token(token, for_update=True)
            if not invite:
                return None
            if invite.team_id != team.id:
                return None
            expires_at = self._ensure_aware(invite.expires_at)
            if expires_at <= _now() or invite.used_count >= invite.max_uses:
                return None

            invite.used_count += 1
            session.flush()
            return self._to_token(invite, team_key=team.team_key)

    # --- internal ---
    @staticmethod
    def _generate_token(length: int = 18) -> str:
        alphabet = string.ascii_letters + string.digits + "-_"
        return "".join(secrets.choice(alphabet) for _ in range(length))

    @staticmethod
    def _team_key_map(session, team_ids) -> Dict[int, str]:
        if not team_ids:
            return {}
        rows = session.execute(select(Team.id, Team.team_key).where(Team.id.in_(team_ids))).all()
        return {row[0]: row[1] for row in rows}

    @staticmethod
    def _to_token(invite, team_key: str) -> InviteToken:
        return InviteToken(
            token=invite.token,
            team_id=team_key,
            created_by=invite.created_by,
            created_at=InviteService._ensure_aware(invite.created_at),
            expires_at=InviteService._ensure_aware(invite.expires_at),
            max_uses=invite.max_uses,
            used_count=invite.used_count,
            default_role=invite.default_role,
        )

    @staticmethod
    def _ensure_aware(dt: datetime) -> datetime:
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt


__all__ = ["InviteService", "InviteToken"]
