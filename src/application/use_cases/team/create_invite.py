"""Create Invite Use Case."""
from __future__ import annotations

import secrets
import string
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from src.domain.entities.invite import Invite
from src.domain.ports.repositories import ITeamRepository, IInviteRepository
from src.domain.value_objects import Role


@dataclass
class CreateInviteRequest:
    """Request DTO for creating an invite."""
    team_id: str
    created_by: str
    role: str = "dev"


@dataclass
class InviteResponse:
    """Response DTO for invite operations."""
    success: bool
    invite: Optional[Invite] = None
    invite_link: str = ""
    message: str = ""
    error: Optional[str] = None


class CreateInviteUseCase:
    """Use case for creating team invites.
    
    Follows Single Responsibility: only handles invite creation.
    """
    
    def __init__(
        self,
        team_repository: ITeamRepository,
        invite_repository: IInviteRepository,
        bot_username: str = "YourAssistantBot",
    ):
        self.team_repository = team_repository
        self.invite_repository = invite_repository
        self.bot_username = bot_username
    
    def execute(self, request: CreateInviteRequest) -> InviteResponse:
        """Create a new invite link."""
        # Validate team exists
        team = self.team_repository.get_by_id(request.team_id)
        if not team:
            return InviteResponse(success=False, error="Team not found")
        
        # Check permission (must be teamlead)
        requester = team.get_member(request.created_by)
        if not requester or not requester.is_teamlead:
            return InviteResponse(success=False, error="Permission denied")
        
        # Generate token
        token = self._generate_token()
        
        # Create invite entity
        invite = Invite.create(
            token=token,
            team_id=request.team_id,
            created_by=request.created_by,
            default_role=request.role,
        )
        
        # Save invite
        self.invite_repository.save(invite)
        
        # Build invite link
        invite_link = f"https://t.me/{self.bot_username}?start=join_{request.team_id}_{token}"
        
        return InviteResponse(
            success=True,
            invite=invite,
            invite_link=invite_link,
            message=f"Ссылка создана для роли {request.role}",
        )
    
    def get_or_create(self, request: CreateInviteRequest) -> InviteResponse:
        """Get existing active invite or create new one."""
        # Check for existing active invite
        existing = self.invite_repository.get_active_for_team(request.team_id, request.role)
        if existing and existing.is_valid:
            invite_link = f"https://t.me/{self.bot_username}?start=join_{request.team_id}_{existing.token}"
            return InviteResponse(
                success=True,
                invite=existing,
                invite_link=invite_link,
                message="Существующая ссылка",
            )
        
        # Create new invite
        return self.execute(request)
    
    def revoke(self, token: str, requester_id: str) -> InviteResponse:
        """Revoke an invite."""
        invite = self.invite_repository.get_by_token(token)
        if not invite:
            return InviteResponse(success=False, error="Invite not found")
        
        # Check permission
        team = self.team_repository.get_by_id(str(invite.team_id))
        if team:
            requester = team.get_member(requester_id)
            if not requester or not requester.is_teamlead:
                return InviteResponse(success=False, error="Permission denied")
        
        success = self.invite_repository.delete(token)
        if success:
            return InviteResponse(success=True, message="Ссылка отозвана")
        
        return InviteResponse(success=False, error="Failed to revoke")
    
    @staticmethod
    def _generate_token(length: int = 18) -> str:
        """Generate a secure random token."""
        alphabet = string.ascii_letters + string.digits + "-_"
        return "".join(secrets.choice(alphabet) for _ in range(length))


__all__ = ["CreateInviteUseCase", "CreateInviteRequest", "InviteResponse"]
