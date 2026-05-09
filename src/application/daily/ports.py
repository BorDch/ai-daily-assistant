from __future__ import annotations

from typing import Protocol

from src.domain.models import ParseResult
from src.integrations.jira.service import JiraSyncResult


class ParserPort(Protocol):
    def parse(self, text: str) -> ParseResult: ...


class JiraPort(Protocol):
    def sync_daily_report(self, parsed: ParseResult, reporter: str) -> JiraSyncResult: ...


__all__ = ["ParserPort", "JiraPort"]

