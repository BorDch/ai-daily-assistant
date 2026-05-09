from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, date, timezone, timedelta
from typing import Callable, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from src.services.schedule_service import ScheduleService, TeamMember


class DailySurveyScheduler:
    """
    Простой планировщик: раз в 30 секунд проверяет, не пора ли слать опрос.
    Отправляет один раз в день в указанное время по часовому поясу команды.
    """

    def __init__(
        self,
        schedule_service: ScheduleService,
        send_func: Callable[[str, str], None],
        tick_seconds: int = 30,
    ):
        self.schedule_service = schedule_service
        self.send_func = send_func
        self.tick_seconds = tick_seconds
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._last_sent: Dict[str, date] = {}

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=2)

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self._tick()
            except Exception:
                logging.exception("Error in DailySurveyScheduler._tick")
            self._stop_event.wait(self.tick_seconds)

    def _tick(self) -> None:
        for team_id in self.schedule_service.list_team_ids():
            cfg = self.schedule_service.get_team_config(team_id)
            
            # Check if polls are enabled for this team
            poll_enabled = getattr(cfg, 'poll_enabled', True)
            if not poll_enabled:
                continue
            
            try:
                tz = ZoneInfo(cfg.timezone)
            except Exception as exc:
                logging.warning(
                    "Unknown timezone '%s' for team %s, fallback to UTC. Error: %s",
                    cfg.timezone,
                    team_id,
                    exc,
                )
                tz = timezone.utc  # не требует tzdata

            now = datetime.now(tz)
            
            # Check if today is a poll day (bitmask: Mon=0, Sun=6)
            poll_days = getattr(cfg, 'poll_days', 31)  # Default: Mon-Fri
            weekday = now.weekday()  # 0=Monday, 6=Sunday
            day_bit = 1 << weekday
            if not (poll_days & day_bit):
                continue  # Not a poll day
            
            target_hour, target_minute = self._parse_time(cfg.daily_time)
            if target_hour is None:
                continue

            if now.hour == target_hour and now.minute == target_minute:
                last = self._last_sent.get(team_id)
                if last == now.date():
                    continue  # уже рассылали сегодня
                self._dispatch_team(team_id, cfg)
                self._last_sent[team_id] = now.date()

    def _dispatch_team(self, team_id, cfg) -> None:
        members = self.schedule_service.list_daily_members(team_id)
        today = datetime.now(timezone.utc).date()
        for member in members:
            # если уже отвечал/пропускал сегодня — не шлём повторно
            if member.last_report_at:
                try:
                    last_date = datetime.fromisoformat(member.last_report_at).date()
                    if last_date == today:
                        continue
                except Exception:
                    pass
            message = self._build_message(member, cfg)
            self.send_func(member.user_id, message)

    @staticmethod
    def _parse_time(time_str: str) -> tuple[Optional[int], Optional[int]]:
        try:
            parts = time_str.strip().split(":")
            if len(parts) != 2:
                return None, None
            hour = int(parts[0])
            minute = int(parts[1])
            if not (0 <= hour <= 23 and 0 <= minute <= 59):
                return None, None
            return hour, minute
        except Exception:
            return None, None

    @staticmethod
    def _build_message(member: TeamMember, cfg) -> str:
        is_first = member.last_report_at is None
        if is_first:
            return (
                f"👋 Доброе утро!\n\n"
                f"Это твой первый daily опрос.\n"
                f"Я задам 3 коротких вопроса, отвечай свободно (можно одним сообщением).\n\n"
                f"✅ Что делал вчера по проекту?\n"
                f"🎯 Что планируешь сегодня?\n"
                f"🚫 Есть ли блокеры? (если нет — напиши \"нет\")\n\n"
                f"Пример:\n"
                f"Вчера: верстка логина\nСегодня: интеграция API\nБлокеры: нет"
            )
        return (
            "📋 Daily Stand-up\n\n"
            "Ответь на 3 вопроса (можно одним сообщением):\n"
            "✅ Что делал вчера?\n"
            "🎯 Что планируешь сегодня?\n"
            "🚫 Есть блокеры?\n\n"
            "Пример:\n"
            "Вчера: рефакторинг API\nСегодня: код-ревью + фиксы багов\nБлокеры: жду доступ к тестовому серверу"
        )


class BlockerEscalationService:
    """
    Service for escalating critical blockers to teamleads.
    Checks for critical blockers and sends notifications.
    """

    def __init__(
        self,
        schedule_service: ScheduleService,
        send_func: Callable[[str, str], None],
        SessionLocal,
    ):
        self.schedule_service = schedule_service
        self.send_func = send_func
        self.SessionLocal = SessionLocal
        self._notified: Dict[str, set] = {}  # team_id -> set of blocker hashes

    def check_and_escalate(self, team_id: str) -> List[Tuple[str, str]]:
        """Check for critical blockers and notify teamleads. Returns list of escalated blockers."""
        from src.services.digest_service import DigestService
        
        cfg = self.schedule_service.get_team_config(team_id)
        digest_service = DigestService(self.SessionLocal)
        
        critical_blockers = digest_service.get_critical_blockers(
            team_id=team_id,
            members=cfg.members,
            hours_back=24
        )
        
        if not critical_blockers:
            return []
        
        # Find teamleads
        teamleads = [m for m in cfg.members if m.role == "teamlead"]
        if not teamleads:
            return []
        
        # Filter out already notified blockers
        team_notified = self._notified.get(team_id, set())
        new_blockers = []
        for user_id, role, desc in critical_blockers:
            blocker_hash = f"{user_id}:{desc[:50]}"
            if blocker_hash not in team_notified:
                new_blockers.append((user_id, role, desc))
                team_notified.add(blocker_hash)
        
        self._notified[team_id] = team_notified
        
        if not new_blockers:
            return []
        
        # Build escalation message
        message = self._build_escalation_message(cfg.name or team_id, new_blockers)
        
        # Send to all teamleads
        escalated = []
        for lead in teamleads:
            try:
                self.send_func(lead.user_id, message)
                escalated.append((lead.user_id, message))
            except Exception as e:
                logging.error(f"Failed to send escalation to {lead.user_id}: {e}")
        
        return escalated

    @staticmethod
    def _build_escalation_message(team_name: str, blockers: List[Tuple[str, str, str]]) -> str:
        """Build escalation notification message."""
        lines = [
            f"🚨 **ЭСКАЛАЦИЯ: Критические блокеры в команде «{team_name}»**\n",
            "Обнаружены критические блокеры, требующие внимания:\n",
        ]
        for user_id, role, desc in blockers:
            lines.append(f"• [{user_id}] ({role}): {desc}")
        lines.append("\nПожалуйста, примите меры для устранения блокеров.")
        return "\n".join(lines)

    def clear_notifications(self, team_id: str) -> None:
        """Clear notification history for a team (call at end of day)."""
        self._notified.pop(team_id, None)


class MissingReportsScheduler:
    """
    Scheduler for checking missing daily reports at end of day.
    Notifies teamleads about team members who haven't reported.
    """
    
    DEFAULT_CHECK_TIME = "18:00"  # Default: 6 PM
    
    def __init__(
        self,
        schedule_service: ScheduleService,
        send_func: Callable[[str, str, Optional[dict]], None],
        SessionLocal,
        check_time: str = DEFAULT_CHECK_TIME,
        tick_seconds: int = 60,
    ):
        self.schedule_service = schedule_service
        self.send_func = send_func
        self.SessionLocal = SessionLocal
        self.check_time = check_time
        self.tick_seconds = tick_seconds
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._last_checked: Dict[str, date] = {}
    
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        logging.info("MissingReportsScheduler started")
    
    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=2)
    
    def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self._tick()
            except Exception:
                logging.exception("Error in MissingReportsScheduler._tick")
            self._stop_event.wait(self.tick_seconds)
    
    def _tick(self) -> None:
        from src.services.reminder_service import ReminderService
        
        target_hour, target_minute = self._parse_time(self.check_time)
        if target_hour is None:
            return
        
        for team_id in self.schedule_service.list_team_ids():
            cfg = self.schedule_service.get_team_config(team_id)
            
            try:
                tz = ZoneInfo(cfg.timezone)
            except Exception:
                tz = timezone.utc
            
            now = datetime.now(tz)
            
            # Check if it's time to check missing reports
            if now.hour == target_hour and now.minute == target_minute:
                last = self._last_checked.get(team_id)
                if last == now.date():
                    continue  # Already checked today
                
                # Check for missing reports and notify teamlead
                reminder_service = ReminderService(
                    SessionLocal=self.SessionLocal,
                    send_notification=self._send_with_keyboard,
                )
                
                result = reminder_service.get_missing_reports(team_id)
                if result.missing:
                    reminder_service.notify_teamlead_missing(team_id, result)
                    logging.info(
                        f"Notified teamlead about {result.missing_count} "
                        f"missing reports in team {team_id}"
                    )
                
                self._last_checked[team_id] = now.date()
    
    def _send_with_keyboard(self, chat_id: int, text: str, keyboard: dict) -> None:
        """Send message with inline keyboard."""
        self.send_func(str(chat_id), text, keyboard)
    
    @staticmethod
    def _parse_time(time_str: str) -> tuple[Optional[int], Optional[int]]:
        try:
            parts = time_str.strip().split(":")
            if len(parts) != 2:
                return None, None
            hour = int(parts[0])
            minute = int(parts[1])
            if not (0 <= hour <= 23 and 0 <= minute <= 59):
                return None, None
            return hour, minute
        except Exception:
            return None, None


__all__ = ["DailySurveyScheduler", "BlockerEscalationService", "MissingReportsScheduler"]
