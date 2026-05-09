"""Service for reminders about missing daily reports."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Callable, List, Optional

from db.repositories import DailyReportRepository, TeamMemberRepository, TeamRepository
from db.session import session_scope

logger = logging.getLogger("bot.reminder")


@dataclass
class MissingReporter:
    """Info about a team member who hasn't reported."""
    user_id: str
    display_name: str
    role: str
    last_report_date: Optional[date] = None
    days_since_report: int = 0


@dataclass
class MissingReportsResult:
    """Result of checking for missing reports."""
    team_id: str
    team_name: str
    check_date: date
    missing: List[MissingReporter]
    reported: List[str]  # user_ids who reported
    
    @property
    def missing_count(self) -> int:
        return len(self.missing)
    
    @property
    def total_expected(self) -> int:
        return len(self.missing) + len(self.reported)


class ReminderService:
    """
    Handles reminders for missing daily reports.
    
    Features:
    - Check who hasn't reported today
    - Send summary to teamlead
    - Send individual reminders to team members
    """
    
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
    
    def get_missing_reports(
        self,
        team_id: str,
        check_date: Optional[date] = None,
    ) -> MissingReportsResult:
        """
        Get list of team members who haven't reported today.
        
        Args:
            team_id: Team key
            check_date: Date to check (default: today)
            
        Returns:
            MissingReportsResult with details
        """
        check_date = check_date or date.today()
        
        with session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            member_repo = TeamMemberRepository(session)
            report_repo = DailyReportRepository(session)
            
            team = team_repo.get_by_key(team_id)
            if not team:
                return MissingReportsResult(
                    team_id=team_id,
                    team_name=team_id,
                    check_date=check_date,
                    missing=[],
                    reported=[],
                )
            
            # Get all active members who should report
            members = member_repo.list_members(team.id)
            active_members = [
                m for m in members 
                if m.status == "active" and m.should_report
            ]
            
            # Get reports for today
            reports = report_repo.get_reports_for_date(team.id, check_date)
            reported_user_ids = {r.user_id for r in reports}
            
            # Find who's missing
            missing = []
            reported = []
            
            for member in active_members:
                if member.user_id in reported_user_ids:
                    reported.append(member.user_id)
                else:
                    # Calculate days since last report
                    days_since = 0
                    if member.last_report_at:
                        delta = datetime.utcnow() - member.last_report_at
                        days_since = delta.days
                    
                    missing.append(MissingReporter(
                        user_id=member.user_id,
                        display_name=member.display_name or member.tg_first_name or member.user_id,
                        role=member.role,
                        last_report_date=member.last_report_at.date() if member.last_report_at else None,
                        days_since_report=days_since,
                    ))
            
            return MissingReportsResult(
                team_id=team_id,
                team_name=team.name,
                check_date=check_date,
                missing=missing,
                reported=reported,
            )
    
    def notify_teamlead_missing(
        self,
        team_id: str,
        result: Optional[MissingReportsResult] = None,
    ) -> int:
        """
        Send notification to teamlead about missing reports.
        
        Args:
            team_id: Team key
            result: Pre-computed result (or will be computed)
            
        Returns:
            Number of teamleads notified
        """
        if not result:
            result = self.get_missing_reports(team_id)
        
        if not result.missing:
            logger.info(f"No missing reports for team {team_id}")
            return 0
        
        # Find teamleads
        teamleads = self._get_teamleads(team_id)
        if not teamleads:
            logger.warning(f"No teamleads found for team {team_id}")
            return 0
        
        # Build message
        message = self._build_teamlead_notification(result)
        keyboard = self._build_reminder_keyboard(team_id)
        
        # Send to all teamleads
        notified = 0
        for tl_user_id in teamleads:
            try:
                if self.send_notification:
                    self.send_notification(int(tl_user_id), message, keyboard)
                    notified += 1
                    logger.info(f"Sent missing reports notification to teamlead {tl_user_id}")
            except Exception as e:
                logger.error(f"Failed to notify teamlead {tl_user_id}: {e}")
        
        return notified
    
    def send_reminders_to_members(
        self,
        team_id: str,
        user_ids: Optional[List[str]] = None,
    ) -> int:
        """
        Send reminder to team members who haven't reported.
        
        Args:
            team_id: Team key
            user_ids: Specific users to remind (or all missing)
            
        Returns:
            Number of reminders sent
        """
        if not user_ids:
            result = self.get_missing_reports(team_id)
            user_ids = [m.user_id for m in result.missing]
        
        if not user_ids:
            return 0
        
        message = self._build_member_reminder()
        keyboard = self._build_daily_keyboard()
        
        sent = 0
        for user_id in user_ids:
            try:
                if self.send_notification:
                    self.send_notification(int(user_id), message, keyboard)
                    sent += 1
                    logger.info(f"Sent daily reminder to {user_id}")
            except Exception as e:
                logger.error(f"Failed to send reminder to {user_id}: {e}")
        
        return sent
    
    def _get_teamleads(self, team_id: str) -> List[str]:
        """Get list of teamlead user_ids for a team."""
        with session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            member_repo = TeamMemberRepository(session)
            
            team = team_repo.get_by_key(team_id)
            if not team:
                return []
            
            members = member_repo.list_members(team.id)
            return [
                m.user_id for m in members 
                if m.role == "teamlead" and m.status == "active"
            ]
    
    def _build_teamlead_notification(self, result: MissingReportsResult) -> str:
        """Build notification message for teamlead."""
        lines = [
            f"⏰ **Не отчитались за {result.check_date.strftime('%d.%m')}**",
            f"Команда: {result.team_name}",
            "",
        ]
        
        for m in result.missing:
            days_info = ""
            if m.days_since_report > 0:
                days_info = f" (последний отчёт {m.days_since_report} дн. назад)"
            elif m.last_report_date is None:
                days_info = " (ни разу не отчитывался)"
            lines.append(f"• {m.display_name}{days_info}")
        
        lines.extend([
            "",
            f"Отчитались: {len(result.reported)}/{result.total_expected}",
        ])
        
        return "\n".join(lines)
    
    def _build_reminder_keyboard(self, team_id: str) -> dict:
        """Build inline keyboard for teamlead notification."""
        return {
            "inline_keyboard": [
                [
                    {
                        "text": "📨 Напомнить всем",
                        "callback_data": f"reminder:send_all:{team_id}",
                    },
                ],
                [
                    {
                        "text": "👥 Кто отчитался",
                        "callback_data": f"reminder:show_reported:{team_id}",
                    },
                ],
            ]
        }
    
    def _build_member_reminder(self) -> str:
        """Build reminder message for team member."""
        return (
            "📝 **Напоминание о daily-отчёте**\n\n"
            "Сегодня вы ещё не отправили отчёт.\n"
            "Пожалуйста, расскажите:\n\n"
            "• Что сделали вчера?\n"
            "• Что планируете сегодня?\n"
            "• Есть ли блокеры?\n\n"
            "_Нажмите кнопку ниже или отправьте текст_"
        )
    
    def _build_daily_keyboard(self) -> dict:
        """Build keyboard for daily reminder."""
        return {
            "inline_keyboard": [
                [
                    {
                        "text": "📝 Отправить отчёт",
                        "callback_data": "menu:daily",
                    },
                ],
                [
                    {
                        "text": "⏭️ Пропустить сегодня",
                        "callback_data": "skip",
                    },
                ],
            ]
        }


__all__ = ["ReminderService", "MissingReportsResult", "MissingReporter"]
