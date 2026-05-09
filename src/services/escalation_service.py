"""Service for automatic escalation of critical blockers."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, List, Optional, TYPE_CHECKING

from db.repositories import TeamMemberRepository, TeamRepository
from db.session import session_scope

if TYPE_CHECKING:
    from db.models import Blocker

logger = logging.getLogger("bot.escalation")


@dataclass
class EscalationTarget:
    """Target for escalation notification."""
    user_id: str  # Telegram user ID
    chat_id: int
    role: str  # teamlead, po
    display_name: Optional[str] = None


@dataclass
class EscalationResult:
    """Result of escalation attempt."""
    blocker_id: int
    escalated: bool
    notified_users: List[str]
    error: Optional[str] = None


class EscalationService:
    """
    Handles automatic escalation of critical/high blockers.
    
    When a blocker with severity critical/high is detected:
    1. Finds teamlead(s) for the team
    2. Sends notification to their Telegram
    3. Records escalation in DB
    """
    
    ESCALATE_SEVERITIES = {"critical", "high"}
    
    def __init__(
        self,
        SessionLocal,
        send_notification: Optional[Callable[[int, str, dict], None]] = None,
    ):
        """
        Args:
            SessionLocal: Database session factory
            send_notification: Callback to send Telegram message
                               (chat_id, text, reply_markup) -> None
        """
        self.SessionLocal = SessionLocal
        self.send_notification = send_notification
    
    def should_escalate(self, severity: Optional[str]) -> bool:
        """Check if blocker severity requires escalation."""
        if not severity:
            return False
        return severity.lower() in self.ESCALATE_SEVERITIES
    
    def escalate_blocker(
        self,
        team_id: str,
        blocker_id: int,
        description: str,
        severity: str,
        reporter_name: str,
        related_task: Optional[str] = None,
    ) -> EscalationResult:
        """
        Escalate a blocker to teamlead(s).
        
        Args:
            team_id: Team key
            blocker_id: Blocker ID in DB
            description: Blocker description
            severity: Blocker severity
            reporter_name: Name of person who reported
            related_task: Related Jira task key (if any)
            
        Returns:
            EscalationResult with details
        """
        result = EscalationResult(
            blocker_id=blocker_id,
            escalated=False,
            notified_users=[],
        )
        
        # Find escalation targets (teamleads)
        targets = self._get_escalation_targets(team_id)
        if not targets:
            result.error = "No teamlead found for escalation"
            logger.warning(f"No escalation targets for team {team_id}")
            return result
        
        # Build notification message
        message = self._build_escalation_message(
            description=description,
            severity=severity,
            reporter_name=reporter_name,
            related_task=related_task,
        )
        
        # Build inline keyboard
        keyboard = self._build_escalation_keyboard(blocker_id)
        
        # Send notifications
        for target in targets:
            try:
                if self.send_notification:
                    self.send_notification(
                        int(target.user_id),
                        message,
                        keyboard,
                    )
                    result.notified_users.append(target.user_id)
                    logger.info(f"Escalation sent to {target.user_id} for blocker {blocker_id}")
            except Exception as e:
                logger.error(f"Failed to notify {target.user_id}: {e}")
        
        # Mark blocker as escalated in DB
        if result.notified_users:
            self._mark_escalated(blocker_id)
            result.escalated = True
        
        return result
    
    def check_and_escalate_blockers(
        self,
        team_id: str,
        blockers: List["Blocker"],
        reporter_name: str,
    ) -> List[EscalationResult]:
        """
        Check list of blockers and escalate critical ones.
        
        Args:
            team_id: Team key
            blockers: List of Blocker domain objects
            reporter_name: Name of reporter
            
        Returns:
            List of escalation results
        """
        results = []
        
        for blocker in blockers:
            if self.should_escalate(blocker.severity):
                result = self.escalate_blocker(
                    team_id=team_id,
                    blocker_id=getattr(blocker, 'id', 0),
                    description=blocker.description,
                    severity=blocker.severity,
                    reporter_name=reporter_name,
                    related_task=blocker.related_task,
                )
                results.append(result)
        
        return results
    
    def _get_escalation_targets(self, team_id: str) -> List[EscalationTarget]:
        """Get list of users to notify (teamleads)."""
        targets = []
        
        with session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            member_repo = TeamMemberRepository(session)
            
            team = team_repo.get_by_key(team_id)
            if not team:
                return targets
            
            # Find teamleads
            members = member_repo.get_team_members(team.id)
            for member in members:
                if member.role == "teamlead" and member.status == "active":
                    targets.append(EscalationTarget(
                        user_id=member.user_id,
                        chat_id=int(member.user_id),
                        role="teamlead",
                        display_name=member.display_name or member.tg_first_name,
                    ))
        
        return targets
    
    def _build_escalation_message(
        self,
        description: str,
        severity: str,
        reporter_name: str,
        related_task: Optional[str],
    ) -> str:
        """Build escalation notification message."""
        severity_icon = "🚨" if severity.lower() == "critical" else "⚠️"
        
        lines = [
            f"{severity_icon} **Блокер требует внимания!**",
            "",
            f"**Severity:** {severity.upper()}",
            f"**От:** {reporter_name}",
        ]
        
        if related_task:
            lines.append(f"**Задача:** {related_task}")
        
        lines.extend([
            "",
            f"**Описание:**",
            description,
            "",
            "_Нажмите кнопку чтобы взять в работу_",
        ])
        
        return "\n".join(lines)
    
    def _build_escalation_keyboard(self, blocker_id: int) -> dict:
        """Build inline keyboard for escalation message."""
        return {
            "inline_keyboard": [
                [
                    {
                        "text": "✅ Взять в работу",
                        "callback_data": f"blocker:take:{blocker_id}",
                    },
                    {
                        "text": "👀 Посмотреть",
                        "callback_data": f"blocker:view:{blocker_id}",
                    },
                ],
                [
                    {
                        "text": "❌ Отклонить",
                        "callback_data": f"blocker:dismiss:{blocker_id}",
                    },
                ],
            ]
        }
    
    def _mark_escalated(self, blocker_id: int) -> None:
        """Mark blocker as escalated in database."""
        try:
            with session_scope(self.SessionLocal) as session:
                from db.models import Blocker as BlockerModel
                blocker = session.query(BlockerModel).filter_by(id=blocker_id).first()
                if blocker:
                    blocker.escalated_at = datetime.utcnow()
                    session.commit()
        except Exception as e:
            logger.error(f"Failed to mark blocker {blocker_id} as escalated: {e}")
    
    def handle_blocker_action(
        self,
        action: str,
        blocker_id: int,
        user_id: str,
    ) -> dict:
        """
        Handle blocker action from inline keyboard.
        
        Args:
            action: "take", "view", "dismiss"
            blocker_id: Blocker ID
            user_id: User who clicked
            
        Returns:
            Response payload for Telegram
        """
        with session_scope(self.SessionLocal) as session:
            from db.models import Blocker as BlockerModel
            blocker = session.query(BlockerModel).filter_by(id=blocker_id).first()
            
            if not blocker:
                return {"text": "❌ Блокер не найден"}
            
            if action == "take":
                blocker.status = "in_progress"
                session.commit()
                return {
                    "text": f"✅ Вы взяли блокер в работу:\n\n{blocker.description[:200]}...",
                    "show_alert": True,
                }
            
            elif action == "dismiss":
                blocker.status = "dismissed"
                session.commit()
                return {
                    "text": "❌ Блокер отклонён",
                    "show_alert": True,
                }
            
            elif action == "view":
                return {
                    "text": f"📋 Блокер:\n\n{blocker.description}\n\nSeverity: {blocker.severity}",
                    "show_alert": True,
                }
        
        return {"text": "Неизвестное действие"}


__all__ = ["EscalationService", "EscalationResult", "EscalationTarget"]
