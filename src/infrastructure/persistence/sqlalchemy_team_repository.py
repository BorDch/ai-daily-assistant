"""SQLAlchemy Team Repository - Implements ITeamRepository."""
from __future__ import annotations

from typing import List, Optional

from src.domain.entities.team import Team, TeamMember
from src.domain.ports.repositories import ITeamRepository
from src.domain.value_objects import Role, MemberStatus, UserId, TeamId

from db.repositories import TeamRepository as DBTeamRepository, TeamMemberRepository as DBMemberRepository
from db.session import session_scope


class SQLAlchemyTeamRepository(ITeamRepository):
    """SQLAlchemy implementation of ITeamRepository.
    
    Adapts the existing db.repositories to the domain interface.
    Follows Dependency Inversion: domain depends on interface, not this implementation.
    """
    
    def __init__(self, session_local):
        self.session_local = session_local
    
    def get_by_id(self, team_id: str) -> Optional[Team]:
        """Get team by ID."""
        with session_scope(self.session_local) as session:
            team_repo = DBTeamRepository(session)
            member_repo = DBMemberRepository(session)
            
            db_team = team_repo.get_by_key(team_id)
            if not db_team:
                return None
            
            # Load members
            db_members = member_repo.list_members(db_team.id)
            
            # Convert to domain entity
            return self._to_domain(db_team, db_members)
    
    def get_by_member(self, user_id: str) -> List[Team]:
        """Get all teams where user is a member."""
        with session_scope(self.session_local) as session:
            member_repo = DBMemberRepository(session)
            team_repo = DBTeamRepository(session)
            
            # Find all memberships for this user
            memberships = member_repo.get_user_memberships(user_id)
            
            teams = []
            for membership in memberships:
                db_team = team_repo.get_by_id(membership.team_id)
                if db_team:
                    db_members = member_repo.list_members(db_team.id)
                    teams.append(self._to_domain(db_team, db_members))
            
            return teams
    
    def save(self, team: Team) -> None:
        """Save or update a team."""
        with session_scope(self.session_local) as session:
            team_repo = DBTeamRepository(session)
            member_repo = DBMemberRepository(session)
            
            # Get or create team
            db_team = team_repo.get_by_key(str(team.team_id))
            if not db_team:
                db_team = team_repo.create_team(
                    team_key=str(team.team_id),
                    name=team.name,
                )
            else:
                db_team.name = team.name
            
            # Update team config
            from db.repositories import TeamConfigRepository
            config_repo = TeamConfigRepository(session)
            config_repo.set_daily_time(db_team.id, team.daily_time)
            config_repo.set_timezone(db_team.id, team.timezone)
            
            # Sync members
            for member in team.members:
                db_member = member_repo.get_member(db_team.id, str(member.user_id))
                if db_member:
                    # Update existing
                    db_member.role = member.role.value
                    db_member.status = member.status.value
                    db_member.should_report = member.should_report
                    db_member.display_name = member.display_name
                    db_member.jira_account_id = member.jira_account_id
                    db_member.jira_display_name = member.jira_display_name
                else:
                    # Create new
                    member_repo.add_member(
                        team_id=db_team.id,
                        user_id=str(member.user_id),
                        role=member.role.value,
                        status=member.status.value,
                        should_report=member.should_report,
                    )
            
            session.flush()
    
    def delete(self, team_id: str) -> bool:
        """Delete a team."""
        with session_scope(self.session_local) as session:
            team_repo = DBTeamRepository(session)
            db_team = team_repo.get_by_key(team_id)
            if not db_team:
                return False
            
            session.delete(db_team)
            return True
    
    def _to_domain(self, db_team, db_members) -> Team:
        """Convert DB models to domain entity."""
        members = []
        for m in db_members:
            member = TeamMember(
                user_id=UserId(m.user_id),
                role=Role.from_string(m.role),
                status=MemberStatus(m.status) if m.status else MemberStatus.ACTIVE,
                should_report=m.should_report,
                display_name=getattr(m, 'display_name', None),
                jira_account_id=getattr(m, 'jira_account_id', None),
                jira_display_name=getattr(m, 'jira_display_name', None),
                last_report_at=getattr(m, 'last_report_at', None),
            )
            members.append(member)
        
        # Get team config
        daily_time = "10:00"
        timezone = "Europe/Moscow"
        poll_days = 31  # Default: Mon-Fri (0b11111)
        poll_enabled = True
        if hasattr(db_team, 'config') and db_team.config:
            daily_time = db_team.config.daily_time or daily_time
            timezone = db_team.config.timezone or timezone
            poll_days = getattr(db_team.config, 'poll_days', poll_days) or poll_days
            poll_enabled = getattr(db_team.config, 'poll_enabled', poll_enabled)
            if poll_enabled is None:
                poll_enabled = True
        
        return Team(
            team_id=TeamId(db_team.team_key),
            name=db_team.name or db_team.team_key,
            members=members,
            daily_time=daily_time,
            timezone=timezone,
            poll_days=poll_days,
            poll_enabled=poll_enabled,
            jira_project_key=None,  # Would need to load from jira config
            jira_board_id=None,
        )


__all__ = ["SQLAlchemyTeamRepository"]
