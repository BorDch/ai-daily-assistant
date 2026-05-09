from __future__ import annotations

from datetime import date, datetime
from typing import List, Optional

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from db.models import Blocker, DailyReport, Invite, Team, TeamConfig, TeamJiraConfig, TeamMember


class TeamRepository:
    def __init__(self, session: Session):
        self.session = session

    def create_team(self, team_key: str, name: str) -> Team:
        team = Team(team_key=team_key, name=name)
        self.session.add(team)
        self.session.flush()
        return team

    def get_by_key(self, team_key: str) -> Optional[Team]:
        return self.session.execute(select(Team).where(Team.team_key == team_key)).scalar_one_or_none()

    def list_team_ids(self) -> List[int]:
        return [row[0] for row in self.session.execute(select(Team.id))]

    def list_team_keys(self) -> List[str]:
        return [row[0] for row in self.session.execute(select(Team.team_key))]


class TeamConfigRepository:
    def __init__(self, session: Session):
        self.session = session

    def get_or_create(self, team_id: int) -> TeamConfig:
        cfg = self.session.execute(select(TeamConfig).where(TeamConfig.team_id == team_id)).scalar_one_or_none()
        if cfg:
            return cfg
        cfg = TeamConfig(team_id=team_id)
        self.session.add(cfg)
        self.session.flush()
        return cfg

    def update_config(self, team_id: int, daily_time: Optional[str] = None, timezone: Optional[str] = None) -> TeamConfig:
        cfg = self.get_or_create(team_id)
        if daily_time:
            cfg.daily_time = daily_time
        if timezone:
            cfg.timezone = timezone
        cfg.updated_at = datetime.utcnow()
        self.session.flush()
        return cfg


class TeamMemberRepository:
    def __init__(self, session: Session):
        self.session = session

    def add_member(self, team_id: int, user_id: str, role: str, status: str, should_report: bool) -> TeamMember:
        existing = self.session.execute(
            select(TeamMember).where(TeamMember.team_id == team_id, TeamMember.user_id == user_id)
        ).scalar_one_or_none()
        if existing:
            return existing
        member = TeamMember(team_id=team_id, user_id=user_id, role=role, status=status, should_report=should_report)
        self.session.add(member)
        self.session.flush()
        return member

    def set_member(
        self, team_id: int, user_id: str, role: Optional[str] = None, status: Optional[str] = None, should_report: Optional[bool] = None
    ) -> TeamMember:
        member = self.session.execute(
            select(TeamMember).where(TeamMember.team_id == team_id, TeamMember.user_id == user_id)
        ).scalar_one_or_none()
        if not member:
            member = TeamMember(team_id=team_id, user_id=user_id)
            self.session.add(member)
        if role is not None:
            member.role = role
        if status is not None:
            member.status = status
        if should_report is not None:
            member.should_report = should_report
        self.session.flush()
        return member

    def remove_member(self, team_id: int, user_id: str) -> bool:
        member = self.session.execute(
            select(TeamMember).where(TeamMember.team_id == team_id, TeamMember.user_id == user_id)
        ).scalar_one_or_none()
        if not member:
            return False
        self.session.delete(member)
        self.session.flush()
        return True

    def list_members(self, team_id: int) -> List[TeamMember]:
        return list(self.session.execute(
            select(TeamMember)
            .where(TeamMember.team_id == team_id)
            .order_by(TeamMember.joined_at, TeamMember.user_id)
        ).scalars())

    def list_daily_members(self, team_id: int) -> List[TeamMember]:
        return list(
            self.session.execute(
                select(TeamMember)
                .where(TeamMember.team_id == team_id, TeamMember.status == "active", TeamMember.should_report.is_(True))
                .order_by(TeamMember.joined_at, TeamMember.user_id)
            ).scalars()
        )

    def update_last_report(self, team_id: int, user_id: str) -> None:
        self.session.execute(
            update(TeamMember)
            .where(TeamMember.team_id == team_id, TeamMember.user_id == user_id)
            .values(last_report_at=datetime.utcnow())
        )

    def find_teamlead_team(self, user_id: str) -> Optional[int]:
        row = self.session.execute(
            select(TeamMember.team_id)
            .where(TeamMember.user_id == user_id, TeamMember.role == "teamlead")
            .order_by(TeamMember.team_id)
        ).first()
        return row[0] if row else None

    def list_user_teams(self, user_id: str) -> List[int]:
        return [row[0] for row in self.session.execute(
            select(TeamMember.team_id)
            .where(TeamMember.user_id == user_id)
            .order_by(TeamMember.team_id)
        )]

    def get_member(self, team_id: int, user_id: str) -> Optional[TeamMember]:
        return self.session.execute(
            select(TeamMember).where(TeamMember.team_id == team_id, TeamMember.user_id == user_id)
        ).scalar_one_or_none()

    def set_jira_account(self, team_id: int, user_id: str, jira_account_id: str, jira_display_name: str, jira_email: str = None) -> Optional[TeamMember]:
        """Link a team member to their Jira account."""
        member = self.get_member(team_id, user_id)
        if not member:
            return None
        member.jira_account_id = jira_account_id
        member.jira_display_name = jira_display_name
        member.jira_email = jira_email
        self.session.flush()
        return member

    def clear_jira_account(self, team_id: int, user_id: str) -> bool:
        """Unlink a team member from their Jira account."""
        member = self.get_member(team_id, user_id)
        if not member:
            return False
        member.jira_account_id = None
        member.jira_display_name = None
        member.jira_email = None
        self.session.flush()
        return True

    def update_telegram_profile(
        self, team_id: int, user_id: str,
        tg_username: Optional[str] = None,
        tg_first_name: Optional[str] = None,
        tg_last_name: Optional[str] = None,
    ) -> Optional[TeamMember]:
        """Update Telegram profile data for a member (auto-sync)."""
        member = self.get_member(team_id, user_id)
        if not member:
            return None
        member.tg_username = tg_username
        member.tg_first_name = tg_first_name
        member.tg_last_name = tg_last_name
        self.session.flush()
        return member

    def set_display_name(self, team_id: int, user_id: str, display_name: str) -> Optional[TeamMember]:
        """Set custom display name for a member."""
        member = self.get_member(team_id, user_id)
        if not member:
            return None
        member.display_name = display_name
        self.session.flush()
        return member


class TeamJiraConfigRepository:
    """Repository for per-team Jira configurations."""
    def __init__(self, session: Session):
        self.session = session

    def get_by_team(self, team_id: int) -> Optional[TeamJiraConfig]:
        return self.session.execute(
            select(TeamJiraConfig).where(TeamJiraConfig.team_id == team_id, TeamJiraConfig.is_active.is_(True))
        ).scalar_one_or_none()

    def create_or_update(
        self,
        team_id: int,
        base_url: str,
        user_email: str,
        api_token_encrypted: str,
        project_key: str,
        board_id: Optional[int] = None,
        story_points_field: Optional[str] = None,
    ) -> TeamJiraConfig:
        cfg = self.session.execute(
            select(TeamJiraConfig).where(TeamJiraConfig.team_id == team_id)
        ).scalar_one_or_none()
        if cfg:
            cfg.base_url = base_url
            cfg.user_email = user_email
            cfg.api_token_encrypted = api_token_encrypted
            cfg.project_key = project_key
            cfg.board_id = board_id
            cfg.story_points_field = story_points_field
            cfg.is_active = True
            cfg.updated_at = datetime.utcnow()
        else:
            cfg = TeamJiraConfig(
                team_id=team_id,
                base_url=base_url,
                user_email=user_email,
                api_token_encrypted=api_token_encrypted,
                project_key=project_key,
                board_id=board_id,
                story_points_field=story_points_field,
            )
            self.session.add(cfg)
        self.session.flush()
        return cfg

    def deactivate(self, team_id: int) -> bool:
        cfg = self.session.execute(
            select(TeamJiraConfig).where(TeamJiraConfig.team_id == team_id)
        ).scalar_one_or_none()
        if not cfg:
            return False
        cfg.is_active = False
        cfg.updated_at = datetime.utcnow()
        self.session.flush()
        return True


class InviteRepository:
    def __init__(self, session: Session):
        self.session = session

    def create_invite(
        self, token: str, team_id: int, created_by: str, expires_at: datetime, max_uses: int, default_role: str
    ) -> Invite:
        invite = Invite(
            token=token,
            team_id=team_id,
            created_by=created_by,
            expires_at=expires_at,
            max_uses=max_uses,
            default_role=default_role,
            used_count=0,
        )
        self.session.add(invite)
        self.session.flush()
        return invite

    def get_by_token(self, token: str, for_update: bool = False) -> Optional[Invite]:
        stmt = select(Invite).where(Invite.token == token)
        if for_update:
            stmt = stmt.with_for_update()
        return self.session.execute(stmt).scalar_one_or_none()

    def list_active(self) -> List[Invite]:
        now = datetime.utcnow()
        return list(
            self.session.execute(
                select(Invite).where(Invite.expires_at > now, Invite.used_count < Invite.max_uses)
            ).scalars()
        )

    def list_active_for_team(self, team_id: int, role: Optional[str] = None) -> List[Invite]:
        now = datetime.utcnow()
        stmt = select(Invite).where(Invite.team_id == team_id, Invite.expires_at > now, Invite.used_count < Invite.max_uses)
        if role:
            stmt = stmt.where(Invite.default_role == role)
        return list(self.session.execute(stmt).scalars())

    def delete(self, token: str) -> bool:
        invite = self.get_by_token(token, for_update=False)
        if not invite:
            return False
        self.session.delete(invite)
        self.session.flush()
        return True


class DailyReportRepository:
    def __init__(self, session: Session):
        self.session = session

    def list_recent(
        self,
        team_id: str,
        user_id: Optional[str] = None,
        since: Optional[datetime] = None,
        limit: int = 10,
    ) -> List[DailyReport]:
        """List recent reports for a team, optionally filtered by user and time."""
        from db.models import Team
        
        # Get internal team ID
        team = self.session.execute(
            select(Team).where(Team.team_key == team_id)
        ).scalar_one_or_none()
        if not team:
            return []
        
        stmt = select(DailyReport).where(DailyReport.team_id == team.id)
        if user_id:
            stmt = stmt.where(DailyReport.user_id == user_id)
        if since:
            stmt = stmt.where(DailyReport.created_at >= since)
        stmt = stmt.order_by(DailyReport.created_at.desc()).limit(limit)
        return list(self.session.execute(stmt).scalars())

    def get_reports_for_date(self, team_id: int, report_date: date) -> List[DailyReport]:
        """Get all reports for a team on a specific date."""
        stmt = select(DailyReport).where(
            DailyReport.team_id == team_id,
            DailyReport.report_date == report_date
        )
        return list(self.session.execute(stmt).scalars())

    def create_report(
        self,
        team_id: Optional[int],
        user_id: str,
        report_date: date,
        raw_text: str,
        parsed_json: Optional[dict],
        jira_status: str,
        jira_sync_result: Optional[dict] = None,
        risks: Optional[list] = None,
    ) -> DailyReport:
        dr = DailyReport(
            team_id=team_id,
            user_id=user_id,
            report_date=report_date,
            raw_text=raw_text,
            parsed_json=parsed_json,
            jira_sync_result=jira_sync_result,
            risks=risks,
            jira_status=jira_status,
        )
        self.session.add(dr)
        self.session.flush()
        return dr


class BlockerRepository:
    """Repository for managing blockers."""
    
    def __init__(self, session: Session):
        self.session = session

    def create_blocker(
        self,
        team_id: int,
        reported_by: str,
        description: str,
        severity: Optional[str] = None,
        blocker_type: Optional[str] = None,
        related_jira_key: Optional[str] = None,
        report_id: Optional[int] = None,
    ) -> Blocker:
        """Create a new blocker record."""
        blocker = Blocker(
            team_id=team_id,
            reported_by=reported_by,
            report_id=report_id,
            description=description,
            severity=severity,
            blocker_type=blocker_type,
            related_jira_key=related_jira_key,
        )
        self.session.add(blocker)
        self.session.flush()
        return blocker

    def get_active_blockers(self, team_id: int) -> List[Blocker]:
        """Get all active blockers for a team."""
        from db.models import Team
        
        team = self.session.execute(
            select(Team).where(Team.team_key == str(team_id))
        ).scalar_one_or_none()
        
        if not team:
            # Try as integer team_id
            stmt = select(Blocker).where(
                Blocker.team_id == team_id,
                Blocker.status == "active"
            ).order_by(Blocker.created_at.desc())
        else:
            stmt = select(Blocker).where(
                Blocker.team_id == team.id,
                Blocker.status == "active"
            ).order_by(Blocker.created_at.desc())
        
        return list(self.session.execute(stmt).scalars())

    def get_blockers_by_severity(self, team_id: int, severity: str) -> List[Blocker]:
        """Get blockers by severity level."""
        stmt = select(Blocker).where(
            Blocker.team_id == team_id,
            Blocker.severity == severity,
            Blocker.status == "active"
        ).order_by(Blocker.created_at.desc())
        return list(self.session.execute(stmt).scalars())

    def escalate_blocker(self, blocker_id: int) -> Optional[Blocker]:
        """Mark a blocker as escalated."""
        blocker = self.session.get(Blocker, blocker_id)
        if blocker:
            blocker.escalated_at = datetime.utcnow()
            self.session.flush()
        return blocker

    def resolve_blocker(self, blocker_id: int) -> Optional[Blocker]:
        """Mark a blocker as resolved."""
        blocker = self.session.get(Blocker, blocker_id)
        if blocker:
            blocker.status = "resolved"
            blocker.resolved_at = datetime.utcnow()
            self.session.flush()
        return blocker

    def set_jira_ticket(self, blocker_id: int, jira_key: str) -> Optional[Blocker]:
        """Set the Jira ticket key for a blocker."""
        blocker = self.session.get(Blocker, blocker_id)
        if blocker:
            blocker.jira_ticket_key = jira_key
            self.session.flush()
        return blocker
