"""Sprint digest service - generates team and personal summaries.

Features:
- Team digest: who's working on what, what's done, blockers, risks
- Personal digest: my tasks, blockers, reminders
- Blocker escalation: notify teamlead about critical blockers
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple
from enum import Enum

from db.repositories import DailyReportRepository, TeamMemberRepository
from db.session import session_scope
from src.domain.models import Blocker, ParseResult


class BlockerSeverity(Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class MemberHealthStatus(Enum):
    """Health status for quick visual scanning."""
    ON_TRACK = "on_track"      # ✅ All good
    RISK = "risk"              # ⚠️ Has blocker/risk/mismatch
    PROBLEM = "problem"        # ❌ Overdue/critical blocker
    UNPLANNED = "unplanned"    # 🟡 Has tasks not in sprint


@dataclass
class MemberStatus:
    """Status summary for a team member."""
    user_id: str
    role: str
    display_name: Optional[str] = None
    tasks_yesterday: List[str] = field(default_factory=list)
    tasks_today: List[str] = field(default_factory=list)
    blockers: List[Tuple[str, BlockerSeverity]] = field(default_factory=list)
    last_report_at: Optional[datetime] = None
    is_overdue: bool = False
    health: MemberHealthStatus = MemberHealthStatus.ON_TRACK
    unmatched_tasks: List[str] = field(default_factory=list)  # Tasks not found in Jira


@dataclass
class SprintInfo:
    """Sprint information from Jira."""
    name: str = ""
    project_key: str = ""
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    total_issues: int = 0
    done: int = 0
    in_progress: int = 0
    to_do: int = 0
    day_number: int = 0
    total_days: int = 0


@dataclass
class TeamDigest:
    """Team sprint digest."""
    team_id: str
    team_name: str
    generated_at: datetime
    total_members: int
    reported_today: int
    members: List[MemberStatus] = field(default_factory=list)
    all_blockers: List[Tuple[str, str, BlockerSeverity]] = field(default_factory=list)  # (user_id, desc, severity)
    critical_blockers: List[Tuple[str, str]] = field(default_factory=list)  # (user_id, desc)
    tasks_completed: int = 0
    tasks_in_progress: int = 0
    risks: List[str] = field(default_factory=list)
    overdue_members: List[Tuple[str, str]] = field(default_factory=list)  # (user_id, display_name)
    unmatched_items: List[Tuple[str, str]] = field(default_factory=list)  # (user_id, task_text)
    sprint_info: Optional[SprintInfo] = None


@dataclass
class PersonalDigest:
    """Personal digest for a team member."""
    user_id: str
    team_name: str
    generated_at: datetime
    my_tasks_yesterday: List[str] = field(default_factory=list)
    my_tasks_today: List[str] = field(default_factory=list)
    my_blockers: List[Tuple[str, BlockerSeverity]] = field(default_factory=list)
    team_blockers_count: int = 0
    overdue_tasks: List[str] = field(default_factory=list)
    reminders: List[str] = field(default_factory=list)


class DigestService:
    """Service for generating team and personal digests."""

    def __init__(self, SessionLocal, jira_service=None):
        self.SessionLocal = SessionLocal
        self.jira_service = jira_service

    @staticmethod
    def _ensure_aware(dt: Optional[datetime]) -> Optional[datetime]:
        """Convert naive datetime to UTC-aware for safe comparisons."""
        if dt is None:
            return None
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt

    def generate_team_digest(self, team_id: str, team_name: str, members: List, days_back: int = 1, team_timezone: str = "UTC") -> TeamDigest:
        """Generate team digest from recent daily reports.
        
        Args:
            team_timezone: Team's timezone (e.g. 'Europe/Moscow') for display times
        """
        import pytz
        
        now_utc = datetime.now(timezone.utc)
        cutoff = now_utc - timedelta(days=days_back)
        
        # Convert to team timezone for display
        try:
            tz = pytz.timezone(team_timezone)
            now_local = now_utc.astimezone(tz)
        except:
            now_local = now_utc

        digest = TeamDigest(
            team_id=team_id,
            team_name=team_name,
            generated_at=now_local,
            total_members=len([m for m in members if m.should_report]),
            reported_today=0,
        )

        with session_scope(self.SessionLocal) as session:
            report_repo = DailyReportRepository(session)

            for member in members:
                if not member.should_report:
                    continue

                # Get recent reports for this member
                reports = report_repo.list_recent(
                    team_id=team_id,
                    user_id=member.user_id,
                    since=cutoff,
                    limit=5
                )

                # Parse last_report_at from string to datetime
                last_report_dt = None
                if member.last_report_at:
                    try:
                        last_report_dt = self._ensure_aware(datetime.fromisoformat(member.last_report_at))
                    except (ValueError, TypeError):
                        pass

                # Use get_display_name() for proper name with priority chain
                display_name = member.get_display_name() if hasattr(member, 'get_display_name') else member.user_id
                
                member_status = MemberStatus(
                    user_id=member.user_id,
                    role=member.role,
                    display_name=display_name,
                    last_report_at=last_report_dt,
                )

                # Check if reported today
                today_start = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
                has_today_report = any(
                    (self._ensure_aware(r.created_at) or datetime.min.replace(tzinfo=timezone.utc)) >= today_start
                    for r in reports
                ) if reports else False

                if has_today_report:
                    digest.reported_today += 1

                # Check if overdue (no report in last 24h and should_report=True)
                if last_report_dt:
                    member_status.is_overdue = (now_utc - last_report_dt) > timedelta(hours=24)
                else:
                    member_status.is_overdue = True

                # Aggregate tasks and blockers from recent reports
                for report in reports:
                    if report.parsed_json:
                        parsed = self._parse_report_json(report.parsed_json)
                        if parsed:
                            member_status.tasks_yesterday.extend(
                                [t.title for t in parsed.tasks_yesterday]
                            )
                            member_status.tasks_today.extend(
                                [t.title for t in parsed.tasks_today]
                            )
                            for blocker in parsed.blockers:
                                severity = self._map_severity(blocker.severity)
                                member_status.blockers.append((blocker.description, severity))
                                digest.all_blockers.append((member.user_id, blocker.description, severity))
                                
                                if severity == BlockerSeverity.CRITICAL:
                                    digest.critical_blockers.append((member.user_id, blocker.description))

                            # Count tasks
                            digest.tasks_completed += len([
                                t for t in parsed.tasks_yesterday
                                if t.status == "completed"
                            ])
                            digest.tasks_in_progress += len(parsed.tasks_today)

                # Determine health status
                if member_status.is_overdue:
                    member_status.health = MemberHealthStatus.PROBLEM
                    display = member_status.display_name or member_status.user_id
                    digest.overdue_members.append((member_status.user_id, display))
                elif any(s == BlockerSeverity.CRITICAL for _, s in member_status.blockers):
                    member_status.health = MemberHealthStatus.PROBLEM
                elif member_status.blockers:
                    member_status.health = MemberHealthStatus.RISK
                else:
                    member_status.health = MemberHealthStatus.ON_TRACK

                digest.members.append(member_status)

        # Generate risks
        digest.risks = self._identify_risks(digest)
        
        # Fetch sprint info from Jira if available
        digest.sprint_info = self._fetch_sprint_info(team_id)
        
        return digest
    
    def _fetch_sprint_info(self, team_id: str) -> Optional[SprintInfo]:
        """Fetch sprint information from Jira."""
        if not self.jira_service:
            return None
        
        try:
            info = self.jira_service.get_active_sprint_info(team_id)
            if not info:
                return None
            
            # Get project key from team config
            cfg = self.jira_service.get_team_config(team_id)
            project_key = cfg.project_key if cfg else ""
            
            # Calculate sprint day
            day_number = 0
            total_days = 0
            if info.get("start_date") and info.get("end_date"):
                from datetime import date
                try:
                    start = date.fromisoformat(info["start_date"])
                    end = date.fromisoformat(info["end_date"])
                    today = date.today()
                    total_days = (end - start).days + 1
                    day_number = min(max((today - start).days + 1, 1), total_days)
                except (ValueError, TypeError):
                    pass
            
            to_do = info.get("total", 0) - info.get("done", 0) - info.get("in_progress", 0)
            
            return SprintInfo(
                name=info.get("name", "Sprint"),
                project_key=project_key,
                start_date=info.get("start_date"),
                end_date=info.get("end_date"),
                total_issues=info.get("total", 0),
                done=info.get("done", 0),
                in_progress=info.get("in_progress", 0),
                to_do=max(0, to_do),
                day_number=day_number,
                total_days=total_days,
            )
        except Exception:
            return None

    def generate_personal_digest(
        self, user_id: str, team_id: str, team_name: str, members: List, days_back: int = 1
    ) -> PersonalDigest:
        """Generate personal digest for a team member."""
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(days=days_back)

        digest = PersonalDigest(
            user_id=user_id,
            team_name=team_name,
            generated_at=now,
        )

        with session_scope(self.SessionLocal) as session:
            report_repo = DailyReportRepository(session)

            # Get my recent reports
            my_reports = report_repo.list_recent(
                team_id=team_id,
                user_id=user_id,
                since=cutoff,
                limit=5
            )

            for report in my_reports:
                if report.parsed_json:
                    parsed = self._parse_report_json(report.parsed_json)
                    if parsed:
                        digest.my_tasks_yesterday.extend([t.title for t in parsed.tasks_yesterday])
                        digest.my_tasks_today.extend([t.title for t in parsed.tasks_today])
                        for blocker in parsed.blockers:
                            severity = self._map_severity(blocker.severity)
                            digest.my_blockers.append((blocker.description, severity))

            # Count team blockers
            for member in members:
                if member.user_id == user_id:
                    continue
                member_reports = report_repo.list_recent(
                    team_id=team_id,
                    user_id=member.user_id,
                    since=cutoff,
                    limit=3
                )
                for report in member_reports:
                    if report.parsed_json:
                        parsed = self._parse_report_json(report.parsed_json)
                        if parsed:
                            digest.team_blockers_count += len(parsed.blockers)

        # Generate reminders
        digest.reminders = self._generate_reminders(digest)
        return digest

    def get_critical_blockers(self, team_id: str, members: List, hours_back: int = 24) -> List[Tuple[str, str, str]]:
        """Get critical blockers for escalation. Returns [(user_id, role, description)]."""
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(hours=hours_back)
        critical = []

        with session_scope(self.SessionLocal) as session:
            report_repo = DailyReportRepository(session)

            for member in members:
                reports = report_repo.list_recent(
                    team_id=team_id,
                    user_id=member.user_id,
                    since=cutoff,
                    limit=3
                )
                for report in reports:
                    if report.parsed_json:
                        parsed = self._parse_report_json(report.parsed_json)
                        if parsed:
                            for blocker in parsed.blockers:
                                if blocker.severity == "critical":
                                    critical.append((member.user_id, member.role, blocker.description))

        return critical

    def get_overloaded_members(self, members: List, task_threshold: int = 5) -> List[Tuple[str, int]]:
        """Find members with too many tasks in progress."""
        # This would need Jira integration to get actual task counts
        # For now, return empty list - will be enhanced with Jira sync
        return []

    def get_jira_risks(self, team_id: str, members: List, hours_back: int = 24) -> List[Tuple[str, str, str]]:
        """Get Jira-related risks from daily reports. Returns [(user_id, risk_type, description)]."""
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(hours=hours_back)
        risks = []

        with session_scope(self.SessionLocal) as session:
            report_repo = DailyReportRepository(session)

            for member in members:
                reports = report_repo.list_recent(
                    team_id=team_id,
                    user_id=member.user_id,
                    since=cutoff,
                    limit=3
                )
                for report in reports:
                    # Check new risks field
                    if report.risks:
                        for risk in report.risks:
                            risk_type = risk.get("risk_type", "unknown")
                            description = risk.get("description", "")
                            issue_key = risk.get("issue_key", "")
                            risks.append((member.user_id, risk_type, f"{issue_key}: {description}"))

        return risks

    def get_active_blockers_from_db(self, team_id: str) -> List[Tuple[str, str, str]]:
        """Get active blockers from blockers table. Returns [(user_id, description, severity)]."""
        from db.repositories import BlockerRepository
        
        blockers = []
        with session_scope(self.SessionLocal) as session:
            blocker_repo = BlockerRepository(session)
            # Get team's internal ID first
            from db.models import Team
            from sqlalchemy import select
            team = session.execute(
                select(Team).where(Team.team_key == team_id)
            ).scalar_one_or_none()
            
            if team:
                active = blocker_repo.get_active_blockers(team.id)
                for b in active:
                    blockers.append((b.reported_by, b.description, b.severity or "medium"))
        
        return blockers

    def get_top_risks(self, team_digest: TeamDigest, top_n: int = 3) -> List[str]:
        """Get top N risks from digest."""
        return team_digest.risks[:top_n]

    def _parse_report_json(self, json_data: dict) -> Optional[ParseResult]:
        """Parse stored JSON into ParseResult."""
        try:
            from src.domain.models import Task, Blocker, ParseResult
            
            tasks_yesterday = [
                Task(
                    title=t.get("title", ""),
                    task_id=t.get("task_id"),
                    status=t.get("status", "unknown")
                )
                for t in json_data.get("tasks_yesterday", [])
            ]
            tasks_today = [
                Task(
                    title=t.get("title", ""),
                    task_id=t.get("task_id"),
                    status=t.get("status", "in_progress")
                )
                for t in json_data.get("tasks_today", [])
            ]
            blockers = [
                Blocker(
                    description=b.get("description", ""),
                    related_task=b.get("related_task"),
                    severity=b.get("severity", "medium")
                )
                for b in json_data.get("blockers", [])
            ]
            
            return ParseResult(
                tasks_yesterday=tasks_yesterday,
                tasks_today=tasks_today,
                blockers=blockers,
                confidence=json_data.get("confidence", 0.5),
                parse_status=json_data.get("parse_status", "unknown")
            )
        except Exception:
            return None

    def _map_severity(self, severity_str: str) -> BlockerSeverity:
        """Map string severity to enum."""
        mapping = {
            "critical": BlockerSeverity.CRITICAL,
            "high": BlockerSeverity.HIGH,
            "medium": BlockerSeverity.MEDIUM,
            "low": BlockerSeverity.LOW,
        }
        return mapping.get(severity_str, BlockerSeverity.MEDIUM)

    def _identify_risks(self, digest: TeamDigest) -> List[str]:
        """Identify risks based on digest data."""
        risks = []

        # Risk: Low reporting rate
        if digest.total_members > 0:
            report_rate = digest.reported_today / digest.total_members
            if report_rate < 0.5:
                risks.append(f"⚠️ Низкий процент отчётов: {digest.reported_today}/{digest.total_members} ({report_rate*100:.0f}%)")

        # Risk: Critical blockers
        if digest.critical_blockers:
            risks.append(f"🚨 Критические блокеры: {len(digest.critical_blockers)} шт.")

        # Risk: Overdue members
        overdue = [m for m in digest.members if m.is_overdue]
        if overdue:
            risks.append(f"⏰ Не отчитались >24ч: {len(overdue)} человек")

        # Risk: Many blockers
        if len(digest.all_blockers) > digest.total_members:
            risks.append(f"🔴 Много блокеров: {len(digest.all_blockers)} на {digest.total_members} человек")

        return risks

    def _generate_reminders(self, digest: PersonalDigest) -> List[str]:
        """Generate personal reminders."""
        reminders = []

        if digest.my_blockers:
            critical = [b for b, s in digest.my_blockers if s == BlockerSeverity.CRITICAL]
            if critical:
                reminders.append(f"🚨 У вас {len(critical)} критических блокеров!")

        if not digest.my_tasks_today:
            reminders.append("📝 Не забудьте заполнить план на сегодня")

        if digest.team_blockers_count > 0:
            reminders.append(f"👥 В команде {digest.team_blockers_count} блокеров - возможно, нужна помощь")

        return reminders


def _get_health_icon(health: MemberHealthStatus) -> str:
    """Get emoji icon for health status."""
    if health == MemberHealthStatus.ON_TRACK:
        return "✅"
    elif health == MemberHealthStatus.RISK:
        return "⚠️"
    elif health == MemberHealthStatus.PROBLEM:
        return "❌"
    elif health == MemberHealthStatus.UNPLANNED:
        return "🟡"
    return "❓"


def _short_name(full_name: str) -> str:
    """Shorten name to 'Имя Ф.' format for better readability."""
    if not full_name:
        return "?"
    parts = full_name.split()
    if len(parts) >= 2:
        return f"{parts[0]} {parts[1][0]}."
    return full_name[:10] if len(full_name) > 10 else full_name


def format_team_digest(digest: TeamDigest) -> str:
    """Format team digest as readable text - optimized for quick scan (5-10 sec).
    
    Shows summary + mini member list. Details in drill-down screens.
    Format per task.md: compact header + metrics + member list (1 line each).
    """
    lines = []
    
    # Header: compact format per task.md
    date_str = digest.generated_at.strftime('%d.%m')
    time_str = digest.generated_at.strftime('%H:%M')
    
    if digest.sprint_info and digest.sprint_info.day_number > 0:
        si = digest.sprint_info
        lines.append(f"📅 Daily-дайджест • {date_str} • {si.name} (день {si.day_number}/{si.total_days})")
    else:
        lines.append(f"📅 Daily-дайджест • {date_str}")
    lines.append(f"📌 Команда: {digest.team_name}")
    lines.append("")
    
    # Compact metrics in one line per task.md
    if digest.sprint_info and digest.sprint_info.total_issues > 0:
        si = digest.sprint_info
        lines.append(f"📊 Done {si.done}/{si.total_issues} • WIP {si.in_progress} • ToDo {si.to_do}")
    else:
        lines.append(f"📊 Done {digest.tasks_completed} • WIP {digest.tasks_in_progress}")
    
    # Reporting status
    reported = digest.reported_today
    total = digest.total_members
    lines.append(f"👥 Отчитались: {reported}/{total}")
    
    # Blockers summary with critical count
    if digest.all_blockers:
        critical_count = sum(1 for _, _, sev in digest.all_blockers if sev == BlockerSeverity.CRITICAL)
        if critical_count > 0:
            lines.append(f"🚧 Блокеры: {len(digest.all_blockers)} (🔴{critical_count} критичных)")
        else:
            lines.append(f"🚧 Блокеры: {len(digest.all_blockers)}")
    
    # Overdue count
    if digest.overdue_members:
        lines.append(f"⏰ Не отчитались: {len(digest.overdue_members)}")
    
    lines.append("")
    lines.append("─" * 20)
    
    # Mini member list (1 line per person, max 10)
    MAX_MEMBERS_IN_DIGEST = 10
    for idx, member in enumerate(digest.members[:MAX_MEMBERS_IN_DIGEST]):
        # Determine icon based on health
        if member.health == MemberHealthStatus.PROBLEM:
            icon = "🔴"
        elif member.health == MemberHealthStatus.RISK:
            icon = "⚠️"
        elif member.is_overdue:
            icon = "❌"
        else:
            icon = "✅"
        
        # Format: icon name — yesterday/today/blockers
        name = _short_name(member.display_name or member.user_id)
        yesterday_count = len(member.tasks_yesterday)
        today_count = len(member.tasks_today)
        blocker_count = len(member.blockers)
        
        # Build status line with explicit labels per user request
        if member.is_overdue:
            status = "не отчитался"
        else:
            status = f"вчера: {yesterday_count} • сегодня: {today_count} • блокеры: {blocker_count}"
        
        lines.append(f"{icon} {name} — {status}")
    
    # Show "and N more" if there are more members
    if len(digest.members) > MAX_MEMBERS_IN_DIGEST:
        remaining = len(digest.members) - MAX_MEMBERS_IN_DIGEST
        lines.append(f"... ещё {remaining} участников")
    
    # Footer with update time
    lines.append("")
    lines.append(f"🕐 {time_str}")

    return "\n".join(lines)


def format_personal_digest(digest: PersonalDigest) -> str:
    """Format personal digest as readable text - shows last submitted report."""
    lines = [
        f"📋 Ваш последний отчёт ({digest.team_name})",
        f"📅 {digest.generated_at.strftime('%d.%m.%Y %H:%M')} UTC",
        "",
    ]

    # What was done yesterday
    if digest.my_tasks_yesterday:
        lines.append("✅ Вчера сделано:")
        for task in digest.my_tasks_yesterday[:5]:
            lines.append(f"  • {task}")
        lines.append("")

    # What was planned for today
    if digest.my_tasks_today:
        lines.append("📌 План на сегодня:")
        for task in digest.my_tasks_today[:5]:
            lines.append(f"  • {task}")
        lines.append("")

    # My blockers
    if digest.my_blockers:
        lines.append("🚧 Блокеры:")
        for desc, severity in digest.my_blockers:
            icon = "🚨" if severity == BlockerSeverity.CRITICAL else "⚠️"
            lines.append(f"  {icon} {desc}")
        lines.append("")

    # Show message if no report data
    if not digest.my_tasks_yesterday and not digest.my_tasks_today and not digest.my_blockers:
        lines.append("Нет данных о последнем отчёте.")

    return "\n".join(lines)
