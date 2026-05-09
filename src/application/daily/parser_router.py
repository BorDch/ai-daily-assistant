from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Optional

from config.settings import ParserSettings
from src.parsers import DailyParser, LLMDailyParser


logger = logging.getLogger("bot.parser_router")


@dataclass
class ParserRouter:
    """Выбор стратегии парсера (LLM vs эвристика) и fallback-логика."""

    settings: ParserSettings
    llm_parser: Optional[LLMDailyParser] = None
    heuristic_parser: Optional[DailyParser] = None

    def __post_init__(self) -> None:
        self.heuristic_parser = self.heuristic_parser or DailyParser()
        self.llm_parser = self.llm_parser or (LLMDailyParser() if self.settings.use_llm else None)

    def parse(self, text: str):
        # Быстрый фильтр пустых/шумовых сообщений: не дергаем LLM
        tokens = [t for t in text.strip().split() if t.strip()]
        if len(tokens) < 3:
            logger.info(
                "parser_choice %s",
                json.dumps(
                    {"strategy": "short_text_guard", "llm_enabled": self.settings.use_llm, "tokens": len(tokens)},
                    ensure_ascii=False,
                ),
            )
            return self.heuristic_parser.parse(text)

        if self.settings.use_llm and self.llm_parser and self.settings.llm_first:
            logger.info(
                "parser_choice %s",
                json.dumps(
                    {"strategy": "llm_first", "fallback_heuristic": bool(self.heuristic_parser)},
                    ensure_ascii=False,
                ),
            )
            result = self.llm_parser.parse(text, debug_logger=logging.getLogger("bot.llm_parser"))
            logger.info(
                "parser_result %s",
                json.dumps(
                    {"used": "llm", "parse_status": result.parse_status, "confidence": result.confidence},
                    ensure_ascii=False,
                ),
            )
            if getattr(result, "llm_fallback", False) and self.heuristic_parser:
                return result
            return result

        # heuristic-first или LLM отключён
        logger.info(
            "parser_choice %s",
            json.dumps(
                {"strategy": "heuristic_first", "llm_enabled": bool(self.llm_parser and self.settings.use_llm)},
                ensure_ascii=False,
            ),
        )
        primary = self.heuristic_parser.parse(text)
        if (
            self.settings.use_llm
            and self.llm_parser
            and primary.parse_status == "invalid"
        ):
            logger.info(
                "parser_choice %s",
                json.dumps(
                    {"strategy": "heuristic_then_llm", "primary_status": primary.parse_status},
                    ensure_ascii=False,
                ),
            )
            result = self.llm_parser.parse(text, debug_logger=logging.getLogger("bot.llm_parser"))
            logger.info(
                "parser_result %s",
                json.dumps(
                    {
                        "used": "llm_after_heuristic",
                        "parse_status": result.parse_status,
                        "confidence": result.confidence,
                    },
                    ensure_ascii=False,
                ),
            )
            return result
        logger.info(
            "parser_result %s",
            json.dumps(
                {"used": "heuristic_only", "parse_status": primary.parse_status, "confidence": primary.confidence},
                ensure_ascii=False,
            ),
        )
        return primary


__all__ = ["ParserRouter"]
