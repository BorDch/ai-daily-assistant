from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import select

from db.models import Team
from db.repositories import TeamConfigRepository, TeamMemberRepository, TeamRepository
from db.session import session_scope


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class TeamMember:
    user_id: str
    display_name: Optional[str] = None  # Custom display name set by user
    status: str = "active"  # active | inactive | pending
    role: str = "dev"  # teamlead | dev | qa
    should_report: bool = True
    joined_at: Optional[str] = None
    last_report_at: Optional[str] = None
    # Telegram profile data (auto-synced)
    tg_username: Optional[str] = None  # @username without @
    tg_first_name: Optional[str] = None
    tg_last_name: Optional[str] = None
    # Jira integration
    jira_account_id: Optional[str] = None
    jira_display_name: Optional[str] = None
    
    def get_display_name(self) -> str:
        """Return best available display name with priority:
        1. display_name (manually set)
        2. jira_display_name (from Jira)
        3. tg_first_name + tg_last_name (Telegram name)
        4. @tg_username (Telegram username)
        5. user_id (fallback)
        """
        if self.display_name:
            return self.display_name
        if self.jira_display_name:
            return self.jira_display_name
        if self.tg_first_name:
            name = self.tg_first_name
            if self.tg_last_name:
                name += " " + self.tg_last_name
            return name
        if self.tg_username:
            return f"@{self.tg_username}"
        return self.user_id
    
    def has_display_name_set(self) -> bool:
        """Check if user has manually set their display_name."""
        return self.display_name is not None


@dataclass
class TeamConfig:
    team_id: str
    name: str = ""
    daily_time: str = "10:00"
    timezone: str = "UTC"
    poll_days: int = 31  # Bitmask: Mon-Fri (0b11111)
    poll_enabled: bool = True
    members: List[TeamMember] = field(default_factory=list)


class ScheduleService:
    """
    Работа с командами/участниками/настройками расписания через Postgres-репозитории.
    API оставлен совместимым с предыдущей in-memory/JSON реализацией.
    """

    def __init__(self, SessionLocal):
        self.SessionLocal = SessionLocal
        self.lock = threading.Lock()

    # --- публичное API ---
    def ensure_member(
        self,
        team_id: str,
        user_id: str,
        role: Optional[str] = None,
        status: str = "active",
        should_report: bool = True,
    ) -> None:
        with self.lock, session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            member_repo = TeamMemberRepository(session)
            config_repo = TeamConfigRepository(session)

            team = self._get_or_create_team(session, team_repo, team_id)
            config_repo.get_or_create(team.id)
            existing = self._find_member(session, team.id, user_id)
            if existing:
                return

            # Only default to teamlead if role is explicitly None (e.g., team creation)
            # When joining via invite, role should always be the invite's default_role
            if role is None:
                resolved_role = "teamlead" if not self._has_team_lead(session, team.id) else "dev"
            else:
                resolved_role = role
            member_repo.add_member(team_id=team.id, user_id=user_id, role=resolved_role, status=status, should_report=should_report)

    def set_daily_time(self, team_id: str, time_str: str) -> None:
        with self.lock, session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            config_repo = TeamConfigRepository(session)
            team = self._get_or_create_team(session, team_repo, team_id)
            config_repo.update_config(team.id, daily_time=time_str)

    def set_timezone(self, team_id: str, tz: str) -> None:
        with self.lock, session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            config_repo = TeamConfigRepository(session)
            team = self._get_or_create_team(session, team_repo, team_id)
            config_repo.update_config(team.id, timezone=tz)

    def get_team_config(self, team_id: str) -> TeamConfig:
        with self.lock, session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            config_repo = TeamConfigRepository(session)
            member_repo = TeamMemberRepository(session)

            team = self._get_or_create_team(session, team_repo, team_id)
            cfg = config_repo.get_or_create(team.id)
            members = member_repo.list_members(team.id)
            poll_days = getattr(cfg, 'poll_days', 31) or 31
            poll_enabled = getattr(cfg, 'poll_enabled', True)
            if poll_enabled is None:
                poll_enabled = True
            return self._to_team_config(team.team_key, team.name, cfg.daily_time, cfg.timezone, poll_days, poll_enabled, members)

    def list_team_ids(self) -> List[str]:
        with session_scope(self.SessionLocal) as session:
            return TeamRepository(session).list_team_keys()

    def list_active_members(self, team_id: str) -> List[str]:
        with session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            member_repo = TeamMemberRepository(session)
            team = self._get_or_create_team(session, team_repo, team_id)
            members = member_repo.list_daily_members(team.id)
            return [m.user_id for m in members]

    def list_user_teams(self, user_id: str) -> List[str]:
        with session_scope(self.SessionLocal) as session:
            member_repo = TeamMemberRepository(session)
            team_ids = member_repo.list_user_teams(user_id)
            if not team_ids:
                return []
            rows = session.execute(select(Team.team_key).where(Team.id.in_(team_ids))).all()
            return [row[0] for row in rows]

    def first_team_for_role(self, user_id: str, role: str = "teamlead") -> Optional[str]:
        with session_scope(self.SessionLocal) as session:
            member_repo = TeamMemberRepository(session)
            team_id = member_repo.find_teamlead_team(user_id) if role == "teamlead" else None
            if not team_id:
                return None
            team = session.get(Team, team_id)
            return team.team_key if team else None

    def list_daily_members(self, team_id: str) -> List[TeamMember]:
        with session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            member_repo = TeamMemberRepository(session)
            team = self._get_or_create_team(session, team_repo, team_id)
            members = member_repo.list_daily_members(team.id)
            return [self._to_member(m) for m in members]

    def is_team_lead(self, team_id: str, user_id: str) -> bool:
        with session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            team = team_repo.get_by_key(team_id)
            if not team:
                return False
            member_repo = TeamMemberRepository(session)
            member = self._find_member(session, team.id, user_id)
            return bool(member and member.role == "teamlead" and member.status == "active")

    def check_admin_rights(self, user_id: str, team_id: str) -> bool:
        return self.is_team_lead(team_id, user_id)

    def toggle_participation(self, team_id: str, user_id: str) -> Optional[bool]:
        with self.lock, session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            member_repo = TeamMemberRepository(session)
            team = self._get_or_create_team(session, team_repo, team_id)
            member = self._find_member(session, team.id, user_id)
            if not member:
                return None
            member.should_report = not member.should_report
            session.flush()
            return member.should_report

    def set_participation(self, team_id: str, user_id: str, should_report: bool) -> Optional[bool]:
        """Set participation status without modifying role or status."""
        with self.lock, session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            team = self._get_or_create_team(session, team_repo, team_id)
            member = self._find_member(session, team.id, user_id)
            if not member:
                return None
            member.should_report = should_report
            session.flush()
            return member.should_report

    def set_member(self, team_id: str, user_id: str, role: str, status: str = "active", should_report: bool = True) -> None:
        with self.lock, session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            member_repo = TeamMemberRepository(session)
            team = self._get_or_create_team(session, team_repo, team_id)
            member_repo.set_member(team.id, user_id, role=role, status=status, should_report=should_report)

    def remove_member(self, team_id: str, user_id: str) -> bool:
        with self.lock, session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            member_repo = TeamMemberRepository(session)
            team = self._get_or_create_team(session, team_repo, team_id)
            return member_repo.remove_member(team.id, user_id)

    def set_display_name(self, team_id: str, user_id: str, display_name: str) -> bool:
        """Set custom display name for a team member."""
        with self.lock, session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            team = self._get_or_create_team(session, team_repo, team_id)
            member = self._find_member(session, team.id, user_id)
            if not member:
                return False
            member.display_name = display_name.strip() if display_name else None
            session.flush()
            return True

    def leave_team(self, team_id: str, user_id: str) -> bool:
        """Remove user from team."""
        with self.lock, session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            member_repo = TeamMemberRepository(session)
            team = team_repo.get_by_key(team_id)
            if not team:
                return False
            member = self._find_member(session, team.id, user_id)
            if not member:
                return False
            return member_repo.remove_member(team.id, user_id)

    def set_member_role(self, team_id: str, user_id: str, role: str) -> bool:
        """Set role for a team member. Cannot change teamlead role."""
        with self.lock, session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            team = team_repo.get_by_key(team_id)
            if not team:
                return False
            member = self._find_member(session, team.id, user_id)
            if not member:
                return False
            # Cannot change teamlead's role
            if member.role == "teamlead":
                return False
            member.role = role
            session.flush()
            return True

    def rename_team(self, team_id: str, new_name: str) -> bool:
        """Rename a team."""
        with self.lock, session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            team = team_repo.get_by_key(team_id)
            if not team:
                return False
            team.name = new_name
            session.flush()
            return True

    def create_team(self, team_id: str, name: str, lead_id: str, lead_should_report: bool) -> TeamConfig:
        with self.lock, session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            member_repo = TeamMemberRepository(session)
            config_repo = TeamConfigRepository(session)

            existing = team_repo.get_by_key(team_id)
            if existing:
                raise ValueError("team_id already exists")
            team = team_repo.create_team(team_key=team_id, name=name)
            config_repo.get_or_create(team.id)
            member_repo.add_member(team.id, lead_id, role="teamlead", status="active", should_report=lead_should_report)
            members = member_repo.list_members(team.id)
            cfg = config_repo.get_or_create(team.id)
            poll_days = getattr(cfg, 'poll_days', 31) or 31
            poll_enabled = getattr(cfg, 'poll_enabled', True)
            if poll_enabled is None:
                poll_enabled = True
            return self._to_team_config(team.team_key, team.name, cfg.daily_time, cfg.timezone, poll_days, poll_enabled, members)

    def update_last_report(self, team_id: str, user_id: str) -> None:
        with self.lock, session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            member_repo = TeamMemberRepository(session)
            team = self._get_or_create_team(session, team_repo, team_id)
            member_repo.update_last_report(team.id, user_id)

    def get_team_internal_id(self, team_key: str) -> Optional[int]:
        """Helper for other services: resolve team_key -> numeric id."""
        with session_scope(self.SessionLocal) as session:
            repo = TeamRepository(session)
            team = repo.get_by_key(team_key)
            return team.id if team else None

    # --- internal helpers ---
    def _get_or_create_team(self, session, team_repo: TeamRepository, team_key: str):
        team = team_repo.get_by_key(team_key)
        if not team:
            team = team_repo.create_team(team_key=team_key, name=team_key)
            TeamConfigRepository(session).get_or_create(team.id)
        return team

    @staticmethod
    def _find_member(session, team_id: int, user_id: str):
        repo = TeamMemberRepository(session)
        return repo.get_member(team_id, user_id)

    @staticmethod
    def _has_team_lead(session, team_id: int) -> bool:
        repo = TeamMemberRepository(session)
        return any(m.role == "teamlead" for m in repo.list_members(team_id))

    @staticmethod
    def _to_member(member) -> TeamMember:
        return TeamMember(
            user_id=member.user_id,
            display_name=getattr(member, "display_name", None),
            status=member.status,
            role=member.role,
            should_report=member.should_report,
            joined_at=member.joined_at.isoformat() if getattr(member, "joined_at", None) else None,
            last_report_at=member.last_report_at.isoformat() if getattr(member, "last_report_at", None) else None,
            tg_username=getattr(member, "tg_username", None),
            tg_first_name=getattr(member, "tg_first_name", None),
            tg_last_name=getattr(member, "tg_last_name", None),
            jira_account_id=getattr(member, "jira_account_id", None),
            jira_display_name=getattr(member, "jira_display_name", None),
        )

    def _to_team_config(self, team_key: str, name: str, daily_time: str, timezone_str: str, poll_days: int, poll_enabled: bool, members_db) -> TeamConfig:
        members = [self._to_member(m) for m in members_db]
        return TeamConfig(team_id=team_key, name=name, daily_time=daily_time, timezone=timezone_str, poll_days=poll_days, poll_enabled=poll_enabled, members=members)

    # --- Telegram profile sync ---
    def sync_telegram_profile(
        self, team_id: str, user_id: str,
        tg_username: Optional[str] = None,
        tg_first_name: Optional[str] = None,
        tg_last_name: Optional[str] = None,
    ) -> bool:
        """Auto-sync Telegram profile data for a member. Does not overwrite display_name."""
        with self.lock, session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            member_repo = TeamMemberRepository(session)
            team = team_repo.get_by_key(team_id)
            if not team:
                return False
            result = member_repo.update_telegram_profile(
                team.id, user_id,
                tg_username=tg_username,
                tg_first_name=tg_first_name,
                tg_last_name=tg_last_name,
            )
            return result is not None

    def set_display_name(self, team_id: str, user_id: str, display_name: str) -> bool:
        """Set custom display name for a member."""
        with self.lock, session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            member_repo = TeamMemberRepository(session)
            team = team_repo.get_by_key(team_id)
            if not team:
                return False
            result = member_repo.set_display_name(team.id, user_id, display_name)
            return result is not None

    def get_member(self, team_id: str, user_id: str) -> Optional[TeamMember]:
        """Get a specific team member."""
        with session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            member_repo = TeamMemberRepository(session)
            team = team_repo.get_by_key(team_id)
            if not team:
                return None
            member = member_repo.get_member(team.id, user_id)
            return self._to_member(member) if member else None

    def toggle_member_participation(self, team_id: str, user_id: str) -> bool:
        """Toggle member's should_report flag."""
        with self.lock, session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            member_repo = TeamMemberRepository(session)
            team = team_repo.get_by_key(team_id)
            if not team:
                return False
            member = member_repo.get_member(team.id, user_id)
            if not member:
                return False
            member.should_report = not member.should_report
            session.flush()
            return True

    def set_poll_days(self, team_id: str, poll_days: int) -> bool:
        """Set poll days bitmask for a team."""
        with self.lock, session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            config_repo = TeamConfigRepository(session)
            team = team_repo.get_by_key(team_id)
            if not team:
                return False
            config = config_repo.get_or_create(team.id)
            config.poll_days = poll_days
            session.flush()
            return True

    def set_poll_enabled(self, team_id: str, enabled: bool) -> bool:
        """Enable or disable polls for a team."""
        with self.lock, session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            config_repo = TeamConfigRepository(session)
            team = team_repo.get_by_key(team_id)
            if not team:
                return False
            config = config_repo.get_or_create(team.id)
            config.poll_enabled = enabled
            session.flush()
            return True


__all__ = ["ScheduleService", "TeamMember", "TeamConfig"]
