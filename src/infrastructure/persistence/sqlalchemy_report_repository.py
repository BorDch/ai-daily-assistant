"""SQLAlchemy Report Repository - Implements IReportRepository."""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import List, Optional

from src.domain.entities.daily_report import DailyReport, Task, Blocker
from src.domain.ports.repositories import IReportRepository
from src.domain.value_objects import Confidence, ParseStatus, UserId, TeamId

from db.session import session_scope


class SQLAlchemyReportRepository(IReportRepository):
    """SQLAlchemy implementation of IReportRepository."""
    
    def __init__(self, session_local):
        self.session_local = session_local
    
    def get_by_id(self, report_id: str) -> Optional[DailyReport]:
        """Get report by ID."""
        with session_scope(self.session_local) as session:
            from db.models import DailyReport as DBReport
            db_report = session.query(DBReport).filter_by(id=report_id).first()
            if not db_report:
                return None
            return self._to_domain(db_report)
    
    def get_by_user(self, user_id: str, limit: int = 10) -> List[DailyReport]:
        """Get recent reports by user."""
        with session_scope(self.session_local) as session:
            from db.models import DailyReport as DBReport
            db_reports = (
                session.query(DBReport)
                .filter_by(user_id=user_id)
                .order_by(DBReport.created_at.desc())
                .limit(limit)
                .all()
            )
            return [self._to_domain(r) for r in db_reports]
    
    def get_by_team(self, team_id: str, limit: int = 50) -> List[DailyReport]:
        """Get recent reports for a team."""
        with session_scope(self.session_local) as session:
            from db.models import DailyReport as DBReport
            db_reports = (
                session.query(DBReport)
                .filter_by(team_id=team_id)
                .order_by(DBReport.created_at.desc())
                .limit(limit)
                .all()
            )
            return [self._to_domain(r) for r in db_reports]
    
    def get_today_by_team(self, team_id: str) -> List[DailyReport]:
        """Get today's reports for a team."""
        with session_scope(self.session_local) as session:
            from db.models import DailyReport as DBReport
            today_start = datetime.combine(date.today(), datetime.min.time())
            today_start = today_start.replace(tzinfo=timezone.utc)
            
            db_reports = (
                session.query(DBReport)
                .filter(
                    DBReport.team_id == team_id,
                    DBReport.created_at >= today_start,
                )
                .all()
            )
            return [self._to_domain(r) for r in db_reports]
    
    def save(self, report: DailyReport) -> None:
        """Save a daily report."""
        with session_scope(self.session_local) as session:
            from db.models import DailyReport as DBReport
            import json
            
            db_report = DBReport(
                id=report.id,
                team_id=str(report.team_id),
                user_id=str(report.user_id),
                report_date=report.created_at.date(),
                raw_text=report.raw_text,
                parsed_json=json.dumps(report.to_dict()),
                jira_status="pending",
            )
            session.add(db_report)
            session.flush()
    
    def _to_domain(self, db_report) -> DailyReport:
        """Convert DB model to domain entity."""
        import json
        
        parsed = {}
        if db_report.parsed_json:
            try:
                parsed = json.loads(db_report.parsed_json)
            except json.JSONDecodeError:
                pass
        
        tasks_yesterday = [
            Task.create(t.get("title", ""), t.get("task_id"), "completed")
            for t in parsed.get("tasks_yesterday", [])
        ]
        tasks_today = [
            Task.create(t.get("title", ""), t.get("task_id"), "in_progress")
            for t in parsed.get("tasks_today", [])
        ]
        blockers = [
            Blocker.create(b.get("description", ""), b.get("related_task"), b.get("severity", "medium"))
            for b in parsed.get("blockers", [])
        ]
        
        return DailyReport(
            id=str(db_report.id),
            user_id=UserId(db_report.user_id),
            team_id=TeamId(db_report.team_id),
            raw_text=db_report.raw_text or "",
            tasks_yesterday=tasks_yesterday,
            tasks_today=tasks_today,
            blockers=blockers,
            confidence=Confidence(parsed.get("confidence", 0.0)),
            parse_status=ParseStatus(parsed.get("parse_status", "invalid")),
            created_at=db_report.created_at or datetime.now(timezone.utc),
        )


__all__ = ["SQLAlchemyReportRepository"]
