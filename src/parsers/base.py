from __future__ import annotations

from typing import Protocol

from src.domain.models import ParseResult


class DailyParserProtocol(Protocol):
    def parse(self, text: str) -> ParseResult: ...


__all__ = ["DailyParserProtocol"]

