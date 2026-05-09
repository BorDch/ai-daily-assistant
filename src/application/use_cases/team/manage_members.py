"""Manage Team Members Use Case."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from src.domain.entities.team import Team, TeamMember
from src.domain.ports.repositories import ITeamRepository
from src.domain.value_objects import Role


@dataclass
class AddMemberRequest:
    """Request DTO for adding a team member."""
    team_id: str
    user_id: str
    role: str = "dev"
    requester_id: str = ""  # Who is making the request


@dataclass
class RemoveMemberRequest:
    """Request DTO for removing a team member."""
    team_id: str
    user_id: str
    requester_id: str = ""


@dataclass
class ChangeMemberRoleRequest:
    """Request DTO for changing member role."""
    team_id: str
    user_id: str
    new_role: str
    requester_id: str = ""


@dataclass
class MemberResponse:
    """Response DTO for member operations."""
    success: bool
    member: Optional[TeamMember] = None
    message: str = ""
    error: Optional[str] = None


class ManageTeamMembersUseCase:
    """Use case for managing team members.
    
    Follows Single Responsibility: only handles member management.
    Follows Open/Closed: new operations can be added without modifying existing.
    """
    
    def __init__(self, team_repository: ITeamRepository):
        self.team_repository = team_repository
    
    def add_member(self, request: AddMemberRequest) -> MemberResponse:
        """Add a new member to the team."""
        team = self.team_repository.get_by_id(request.team_id)
        if not team:
            return MemberResponse(success=False, error="Team not found")
        
        # Check if requester has permission (must be teamlead)
        if request.requester_id:
            requester = team.get_member(request.requester_id)
            if not requester or not requester.is_teamlead:
                return MemberResponse(success=False, error="Permission denied")
        
        # Add member
        role = Role.from_string(request.role)
        member = team.add_member(request.user_id, role)
        
        self.team_repository.save(team)
        
        return MemberResponse(
            success=True,
            member=member,
            message=f"Участник добавлен с ролью {role.value}",
        )
    
    def remove_member(self, request: RemoveMemberRequest) -> MemberResponse:
        """Remove a member from the team."""
        team = self.team_repository.get_by_id(request.team_id)
        if not team:
            return MemberResponse(success=False, error="Team not found")
        
        # Check permission
        if request.requester_id:
            requester = team.get_member(request.requester_id)
            # Can remove self (leave) or teamlead can remove others
            is_self = request.requester_id == request.user_id
            is_lead = requester and requester.is_teamlead
            if not is_self and not is_lead:
                return MemberResponse(success=False, error="Permission denied")
        
        # Cannot remove teamlead
        member = team.get_member(request.user_id)
        if not member:
            return MemberResponse(success=False, error="Member not found")
        if member.is_teamlead:
            return MemberResponse(success=False, error="Cannot remove teamlead")
        
        success = team.remove_member(request.user_id)
        if success:
            self.team_repository.save(team)
            return MemberResponse(success=True, message="Участник удалён из команды")
        
        return MemberResponse(success=False, error="Failed to remove member")
    
    def change_role(self, request: ChangeMemberRoleRequest) -> MemberResponse:
        """Change a member's role."""
        team = self.team_repository.get_by_id(request.team_id)
        if not team:
            return MemberResponse(success=False, error="Team not found")
        
        # Only teamlead can change roles
        if request.requester_id:
            requester = team.get_member(request.requester_id)
            if not requester or not requester.is_teamlead:
                return MemberResponse(success=False, error="Permission denied")
        
        member = team.get_member(request.user_id)
        if not member:
            return MemberResponse(success=False, error="Member not found")
        
        # Cannot change teamlead's role
        if member.is_teamlead:
            return MemberResponse(success=False, error="Cannot change teamlead role")
        
        # Validate new role
        new_role = Role.from_string(request.new_role)
        if new_role == Role.TEAMLEAD:
            return MemberResponse(success=False, error="Cannot assign teamlead role")
        
        member.role = new_role
        self.team_repository.save(team)
        
        return MemberResponse(
            success=True,
            member=member,
            message=f"Роль изменена на {new_role.value}",
        )
    
    def set_display_name(self, team_id: str, user_id: str, display_name: str) -> MemberResponse:
        """Set member's display name."""
        team = self.team_repository.get_by_id(team_id)
        if not team:
            return MemberResponse(success=False, error="Team not found")
        
        member = team.get_member(user_id)
        if not member:
            return MemberResponse(success=False, error="Member not found")
        
        member.display_name = display_name
        self.team_repository.save(team)
        
        return MemberResponse(
            success=True,
            member=member,
            message=f"Имя изменено на {display_name}",
        )
    
    def toggle_participation(self, team_id: str, user_id: str, should_report: bool) -> MemberResponse:
        """Toggle member's daily participation."""
        team = self.team_repository.get_by_id(team_id)
        if not team:
            return MemberResponse(success=False, error="Team not found")
        
        member = team.get_member(user_id)
        if not member:
            return MemberResponse(success=False, error="Member not found")
        
        member.should_report = should_report
        self.team_repository.save(team)
        
        status = "включено" if should_report else "отключено"
        return MemberResponse(
            success=True,
            member=member,
            message=f"Участие в опросах {status}",
        )


__all__ = [
    "ManageTeamMembersUseCase",
    "AddMemberRequest",
    "RemoveMemberRequest",
    "ChangeMemberRoleRequest",
    "MemberResponse",
]
