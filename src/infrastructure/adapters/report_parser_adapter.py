"""Report Parser Adapter - Adapts existing parsers to IReportParser interface."""
from __future__ import annotations

from typing import Optional

from src.application.use_cases.daily.submit_report import IReportParser
from src.parsers import DailyParser, LLMDailyParser


class HeuristicParserAdapter(IReportParser):
    """Adapter for heuristic parser."""
    
    def __init__(self):
        self._parser = DailyParser()
    
    def parse(self, text: str) -> dict:
        result = self._parser.parse(text)
        return result.to_dict()


class LLMParserAdapter(IReportParser):
    """Adapter for LLM parser with heuristic fallback."""
    
    def __init__(self, llm_parser: Optional[LLMDailyParser] = None):
        self._parser = llm_parser or LLMDailyParser()
    
    def parse(self, text: str) -> dict:
        result = self._parser.parse(text)
        return result.to_dict()


class CompositeParserAdapter(IReportParser):
    """Composite parser that tries LLM first, falls back to heuristic."""
    
    def __init__(self, use_llm: bool = True):
        self._heuristic = DailyParser()
        self._llm = LLMDailyParser() if use_llm else None
        self._use_llm = use_llm
    
    def parse(self, text: str) -> dict:
        # Short text guard
        tokens = [t for t in text.strip().split() if t.strip()]
        if len(tokens) < 3:
            return self._heuristic.parse(text).to_dict()
        
        if self._use_llm and self._llm:
            result = self._llm.parse(text)
            return result.to_dict()
        
        return self._heuristic.parse(text).to_dict()


__all__ = ["HeuristicParserAdapter", "LLMParserAdapter", "CompositeParserAdapter"]
