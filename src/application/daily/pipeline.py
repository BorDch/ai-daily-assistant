from __future__ import annotations

import json
import logging
from datetime import date
from typing import Callable, Optional, TYPE_CHECKING

from src.application.daily.dto import DailyReportRequest, DailyReportResponse
from src.application.daily.parser_router import ParserRouter
from src.application.daily.ports import JiraPort
from src.domain.models import ParseResult

if TYPE_CHECKING:
    from src.services.jira_status_checker import JiraStatusChecker
    from src.services.jira_integration_service import JiraIntegrationService
    from src.services.escalation_service import EscalationService

logger = logging.getLogger("bot.pipeline")


class DailyReportPipeline:
    """
    Use-case: парсим отчет, при необходимости синхронизируем с Jira и сохраняем историю.
    """

    def __init__(
        self,
        parser_router: ParserRouter,
        jira_service: Optional[JiraPort] = None,
        save_report: Optional[Callable[[dict], None]] = None,
        status_checker: Optional["JiraStatusChecker"] = None,
        jira_integration_service: Optional["JiraIntegrationService"] = None,
        escalation_service: Optional["EscalationService"] = None,
    ):
        self.parser_router = parser_router
        self.jira_service = jira_service
        self.save_report = save_report
        self.status_checker = status_checker
        self.jira_integration_service = jira_integration_service
        self.escalation_service = escalation_service

    def process_report(
        self,
        user_id: str,
        raw_text: str,
        team_id: Optional[str] = None,
        parsed: Optional[ParseResult] = None,
        skip_jira: bool = False,
    ) -> DailyReportResponse:
        request = DailyReportRequest(user_id=user_id, text=raw_text, team_id=team_id)
        parsed = parsed or self.parser_router.parse(request.text)
        logger.info(
            "parsed_report %s",
            json.dumps(
                {
                    "user_id": request.user_id,
                    "parse_status": parsed.parse_status,
                    "confidence": parsed.confidence,
                    "tasks_yesterday": len(parsed.tasks_yesterday),
                    "tasks_today": len(parsed.tasks_today),
                    "blockers": len(parsed.blockers),
                },
                ensure_ascii=False,
            ),
        )

        jira_result = None
        jira_error = None
        jira_status = "skipped"

        if not skip_jira and parsed.parse_status != "invalid" and self.jira_service is not None:
            try:
                jira_result = self.jira_service.sync_daily_report(parsed, reporter=request.user_id)
                jira_status = "synced"
                logger.info(
                    "jira_sync_success %s",
                    json.dumps(
                        {
                            "created": jira_result.created_issues,
                            "commented": jira_result.commented_issues,
                            "missing_or_forbidden": getattr(jira_result, "missing_or_forbidden", []),
                        },
                        ensure_ascii=False,
                    ),
                )
            except Exception as exc:  # noqa: BLE001
                jira_error = f"Ошибка Jira: {exc}"
                jira_status = "error"
                logger.error("jira_sync_error %s", jira_error)
        elif self.jira_service is None or skip_jira:
            logger.info("jira_skipped %s", json.dumps({"reason": "jira_service_none"}, ensure_ascii=False))
        else:
            logger.info(
                "jira_skipped %s",
                json.dumps({"reason": "parse_status_invalid", "parse_status": parsed.parse_status}, ensure_ascii=False),
            )

        # Status verification against Jira
        status_check = None
        if not skip_jira and team_id and self.status_checker and parsed.parse_status != "invalid":
            try:
                # Get user's Jira account ID for assignee check
                user_jira_id = None
                if self.jira_integration_service:
                    cfg = self.jira_integration_service.get_team_config(team_id)
                    if cfg:
                        # Try to get user's Jira ID from team member
                        from db.repositories import TeamMemberRepository, TeamRepository
                        from db.session import session_scope
                        with session_scope(self.jira_integration_service.SessionLocal) as session:
                            team_repo = TeamRepository(session)
                            member_repo = TeamMemberRepository(session)
                            team = team_repo.get_by_key(team_id)
                            if team:
                                member = member_repo.get_member(team.id, user_id)
                                if member:
                                    user_jira_id = member.jira_account_id
                
                status_check = self.status_checker.check_report(
                    team_id=team_id,
                    user_id=user_id,
                    parsed=parsed,
                    user_jira_account_id=user_jira_id,
                )
                if status_check.has_mismatches:
                    logger.info(
                        "status_check_mismatches %s",
                        json.dumps(status_check.to_dict(), ensure_ascii=False),
                    )
            except Exception as exc:  # noqa: BLE001
                logger.error("status_check_error %s", exc)

        if self.save_report and not skip_jira:
            try:
                self.save_report(
                    {
                        "team_id": team_id,
                        "user_id": user_id,
                        "report_date": date.today(),
                        "raw_text": raw_text,
                        "parsed_json": parsed.to_dict(),
                        "jira_status": jira_status,
                        "status_check": status_check.to_dict() if status_check else None,
                    }
                )
            except Exception as exc:  # noqa: BLE001
                logger.error("save_report_error %s", exc)

        # Auto-escalate critical/high blockers
        escalation_results = []
        if team_id and self.escalation_service and parsed.blockers:
            try:
                # Get reporter name
                reporter_name = user_id
                if self.jira_integration_service:
                    from db.repositories import TeamMemberRepository, TeamRepository
                    from db.session import session_scope
                    with session_scope(self.jira_integration_service.SessionLocal) as session:
                        team_repo = TeamRepository(session)
                        member_repo = TeamMemberRepository(session)
                        team = team_repo.get_by_key(team_id)
                        if team:
                            member = member_repo.get_member(team.id, user_id)
                            if member:
                                reporter_name = member.display_name or member.tg_first_name or user_id
                
                for blocker in parsed.blockers:
                    if self.escalation_service.should_escalate(blocker.severity):
                        result = self.escalation_service.escalate_blocker(
                            team_id=team_id,
                            blocker_id=0,  # ID not available yet
                            description=blocker.description,
                            severity=blocker.severity,
                            reporter_name=reporter_name,
                            related_task=blocker.related_task,
                        )
                        escalation_results.append(result)
                        if result.escalated:
                            logger.info(
                                "blocker_escalated %s",
                                json.dumps({
                                    "severity": blocker.severity,
                                    "notified": result.notified_users,
                                }, ensure_ascii=False),
                            )
            except Exception as exc:  # noqa: BLE001
                logger.error("escalation_error %s", exc)

        message = self._build_user_message(parsed, jira_result, jira_error, status_check, escalation_results)
        return DailyReportResponse(
            parse_result=parsed,
            jira_result=jira_result,
            message=message,
            status_check=status_check,
        )

    def _build_user_message(
        self,
        parsed: ParseResult,
        jira_result,
        jira_error: Optional[str] = None,
        status_check=None,
        escalation_results=None,
    ) -> str:
        # If Jira was skipped (no result, no error, no status_check), show simple message
        if not jira_result and not jira_error and not status_check:
            lines = [
                "✅ Отчёт записан",
                "",
                f"📋 Вчера: {len(parsed.tasks_yesterday)} задач",
                f"📅 Сегодня: {len(parsed.tasks_today)} задач",
                f"🚧 Блокеры: {len(parsed.blockers)}",
            ]
            if parsed.parse_status == "invalid":
                lines.append("")
                lines.append("⚠️ Отчет нераспознан. Отправьте в формате: Вчера: ...; Сегодня: ...; Блокеры: ...")
            
            # Add escalation info even when Jira skipped
            if escalation_results:
                escalated = [r for r in escalation_results if r.escalated]
                if escalated:
                    lines.append("")
                    lines.append(f"🚨 Эскалировано блокеров: {len(escalated)}")
                    lines.append("   Тимлид уведомлён")
            
            return "\n".join(lines)
        
        # Jira was attempted - show detailed message
        lines = [
            f"Вчера: {len(parsed.tasks_yesterday)} задач",
            f"Сегодня: {len(parsed.tasks_today)} задач",
            f"Блокеры: {len(parsed.blockers)}",
        ]
        if parsed.parse_status == "invalid":
            lines.append(
                "Отчет нераспознан. Отправьте в формате: Вчера: ...; Сегодня: ...; Блокеры: ..."
            )
        if jira_result:
            if jira_result.created_issues:
                lines.append("Создано задач: " + ", ".join(jira_result.created_issues))
            if jira_result.commented_issues:
                lines.append("Добавлены комментарии: " + ", ".join(jira_result.commented_issues))
        if jira_error:
            lines.append(jira_error)
        
        # Add status mismatches warnings
        if status_check and status_check.has_mismatches:
            lines.append("")
            lines.append("⚠️ Расхождения с Jira:")
            for m in status_check.mismatches[:3]:  # Show max 3
                lines.append(f"  • {m.mismatch_message}")
            if len(status_check.mismatches) > 3:
                lines.append(f"  ...и ещё {len(status_check.mismatches) - 3}")
        
        # Add escalation info
        if escalation_results:
            escalated = [r for r in escalation_results if r.escalated]
            if escalated:
                lines.append("")
                lines.append(f"🚨 Эскалировано блокеров: {len(escalated)}")
                lines.append("   Тимлид уведомлён")
        
        return "\n".join(lines)


__all__ = ["DailyReportPipeline", "DailyReportResponse", "DailyReportRequest"]
