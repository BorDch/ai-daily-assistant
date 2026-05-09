from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, TYPE_CHECKING

from src.domain.models import ParseResult
from src.integrations.jira.service import JiraSyncResult

if TYPE_CHECKING:
    from src.services.jira_status_checker import StatusCheckResult


@dataclass
class DailyReportRequest:
    user_id: str
    text: str
    team_id: str | None = None


@dataclass
class DailyReportResponse:
    parse_result: ParseResult
    jira_result: Optional[JiraSyncResult]
    message: str
    status_check: Optional["StatusCheckResult"] = None  # Jira status verification


__all__ = ["DailyReportRequest", "DailyReportResponse"]
