"""Submit Daily Report Use Case."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from src.domain.entities.daily_report import DailyReport, Task, Blocker
from src.domain.entities.team import Team
from src.domain.ports.repositories import ITeamRepository, IReportRepository
from src.domain.ports.gateways import IJiraGateway, TaskMatch
from src.domain.value_objects import Confidence, ParseStatus


@dataclass
class SubmitReportRequest:
    """Request DTO for submitting a daily report."""
    user_id: str
    team_id: str
    raw_text: str
    skip_jira: bool = False


@dataclass
class SubmitReportResponse:
    """Response DTO for submit report use case."""
    success: bool
    report: Optional[DailyReport] = None
    matched_tasks: List[TaskMatch] = field(default_factory=list)
    needs_confirmation: bool = False
    message: str = ""
    error: Optional[str] = None


class IReportParser:
    """Interface for report parsing (can be heuristic or LLM-based)."""
    
    def parse(self, text: str) -> dict:
        """Parse report text and return structured data."""
        raise NotImplementedError


class SubmitDailyReportUseCase:
    """Use case for submitting a daily report.
    
    Follows Single Responsibility: only handles report submission flow.
    Follows Dependency Inversion: depends on abstractions (interfaces).
    """
    
    def __init__(
        self,
        team_repository: ITeamRepository,
        report_repository: IReportRepository,
        parser: IReportParser,
        jira_gateway: Optional[IJiraGateway] = None,
    ):
        self.team_repository = team_repository
        self.report_repository = report_repository
        self.parser = parser
        self.jira_gateway = jira_gateway
    
    def execute(self, request: SubmitReportRequest) -> SubmitReportResponse:
        """Execute the use case."""
        # 1. Validate team membership
        team = self.team_repository.get_by_id(request.team_id)
        if not team:
            return SubmitReportResponse(
                success=False,
                error="Team not found",
                message="Команда не найдена.",
            )
        
        member = team.get_member(request.user_id)
        if not member:
            return SubmitReportResponse(
                success=False,
                error="Not a team member",
                message="Вы не являетесь участником команды.",
            )
        
        # 2. Parse the report
        parsed = self.parser.parse(request.raw_text)
        
        # 3. Create domain entity
        report = self._create_report(request, parsed)
        
        # 4. Match to Jira if configured and not skipped
        matched_tasks = []
        needs_confirmation = False
        
        if not request.skip_jira and team.has_jira and self.jira_gateway:
            matched_tasks = self._match_tasks(report, team, member.jira_account_id)
            needs_confirmation = any(m.needs_confirmation for m in matched_tasks)
        
        # 5. If confirmation needed, don't save yet
        if needs_confirmation:
            return SubmitReportResponse(
                success=True,
                report=report,
                matched_tasks=matched_tasks,
                needs_confirmation=True,
                message="Требуется подтверждение сопоставления задач.",
            )
        
        # 6. Save report
        self.report_repository.save(report)
        
        # 7. Update member's last report time
        member.update_last_report()
        self.team_repository.save(team)
        
        # 8. Build success message
        message = self._build_message(report, matched_tasks)
        
        return SubmitReportResponse(
            success=True,
            report=report,
            matched_tasks=matched_tasks,
            needs_confirmation=False,
            message=message,
        )
    
    def _create_report(self, request: SubmitReportRequest, parsed: dict) -> DailyReport:
        """Create DailyReport entity from parsed data."""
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
        
        return DailyReport.create(
            user_id=request.user_id,
            team_id=request.team_id,
            raw_text=request.raw_text,
            tasks_yesterday=tasks_yesterday,
            tasks_today=tasks_today,
            blockers=blockers,
            confidence=parsed.get("confidence", 0.0),
            parse_status=parsed.get("parse_status", "invalid"),
        )
    
    def _match_tasks(
        self,
        report: DailyReport,
        team: Team,
        jira_account_id: Optional[str],
    ) -> List[TaskMatch]:
        """Match report tasks to Jira issues."""
        # This would delegate to MatchTasksToJiraUseCase
        # For now, return empty list
        return []
    
    def _build_message(self, report: DailyReport, matched_tasks: List[TaskMatch]) -> str:
        """Build user-facing message."""
        lines = [
            f"Вчера: {len(report.tasks_yesterday)} задач",
            f"Сегодня: {len(report.tasks_today)} задач",
            f"Блокеры: {len(report.blockers)}",
        ]
        
        if matched_tasks:
            linked = [m for m in matched_tasks if m.matched_key]
            if linked:
                lines.append("\n🔗 Связанные задачи Jira:")
                for m in linked:
                    lines.append(f"  • {m.matched_key}")
        
        return "\n".join(lines)


__all__ = ["SubmitDailyReportUseCase", "SubmitReportRequest", "SubmitReportResponse", "IReportParser"]
