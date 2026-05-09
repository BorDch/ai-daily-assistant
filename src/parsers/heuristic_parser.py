from __future__ import annotations

import re
from typing import Dict, List, Optional, Sequence

from src.models import Blocker, ParseResult, ParserConfig, Task


class DailyParser:
    TASK_ID_PATTERN = re.compile(r"[A-Z]{2,6}-\d{1,5}")
    SECTION_PATTERN = re.compile(
        r"(?i)(вчера|сегодня|блокер(?:ы)?|blockers?|today|yesterday)\s*[:\-]"
    )

    BLOCKER_HINTS = (
        "блокер",
        "не могу",
        "не получается",
        "сломал",
        "сломалось",
        "упало",
        "падает",
        "не работает",
        "blocked",
        "fail",
    )
    BLOCKER_NEGATIONS = {"нет", "отсутствует", "отсутствуют", "no", "none"}

    def __init__(self, config: Optional[ParserConfig] = None):
        self.config = config or ParserConfig()

    def parse(self, text: str) -> ParseResult:
        normalized = text.strip()
        if not normalized:
            return self._empty_result(confidence=0.05, status="invalid")

        sections = self._extract_sections(normalized)
        yesterday_tasks = self._extract_tasks(
            sections.get("yesterday"), status="completed"
        )
        today_tasks = self._extract_tasks(sections.get("today"), status="in_progress")
        blockers = self._extract_blockers(sections.get("blockers"))

        if not sections:
            ad_hoc = self._extract_from_free_form(normalized)
            yesterday_tasks = yesterday_tasks or ad_hoc["yesterday"]
            today_tasks = today_tasks or ad_hoc["today"]
            blockers = blockers or ad_hoc["blockers"]

        confidence = self._estimate_confidence(
            normalized, sections, yesterday_tasks, today_tasks, blockers
        )
        parse_status = self._classify_status(
            normalized, sections, yesterday_tasks, today_tasks, blockers, confidence
        )

        if parse_status == "invalid":
            return self._empty_result(confidence=min(confidence, 0.5), status="invalid")

        return ParseResult(
            tasks_yesterday=yesterday_tasks,
            tasks_today=today_tasks,
            blockers=blockers,
            confidence=confidence,
            parse_status=parse_status,
        )

    def _empty_result(self, confidence: float, status: str) -> ParseResult:
        return ParseResult(
            tasks_yesterday=[],
            tasks_today=[],
            blockers=[],
            confidence=confidence,
            parse_status=status,
        )

    def _extract_sections(self, text: str) -> Dict[str, str]:
        matches = list(self.SECTION_PATTERN.finditer(text))
        sections: Dict[str, str] = {}
        if not matches:
            return sections

        for idx, match in enumerate(matches):
            start = match.end()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
            segment = text[start:end].strip(" \n\t:-")
            key = match.group(1).lower()
            mapped_key = self._map_section_key(key)
            if mapped_key and segment:
                sections[mapped_key] = segment
        return sections

    def _map_section_key(self, raw: str) -> Optional[str]:
        raw_lower = raw.lower()
        if "вчера" in raw_lower or "yesterday" in raw_lower:
            return "yesterday"
        if "сегодня" in raw_lower or "today" in raw_lower:
            return "today"
        if "блок" in raw_lower or "blocker" in raw_lower:
            return "blockers"
        return None

    def _extract_tasks(self, segment: Optional[str], status: str) -> List[Task]:
        if not segment:
            return []
        candidates = self._split_items(segment)
        tasks: List[Task] = []
        for candidate in candidates:
            cleaned = candidate.strip(" ;.-\n\t")
            if not cleaned:
                continue
            tasks.append(
                Task(
                    title=cleaned,
                    task_id=self._extract_task_id(cleaned),
                    status=status,
                )
            )
        return tasks

    def _extract_blockers(self, segment: Optional[str]) -> List[Blocker]:
        if not segment:
            return []
        candidates = self._split_items(segment)
        blockers: List[Blocker] = []
        for candidate in candidates:
            cleaned = candidate.strip(" ;.-\n\t")
            if not cleaned:
                continue
            if cleaned.lower() in self.BLOCKER_NEGATIONS:
                continue
            blockers.append(
                Blocker(
                    description=cleaned,
                    related_task=self._extract_task_id(cleaned),
                    severity=self._guess_severity(cleaned),
                )
            )
        return blockers

    def _split_items(self, text: str) -> List[str]:
        parts = re.split(
            r"[;\n]+|,\s*(?=(?:вчера|сегодня|блок|blocker|today|yesterday))", text, flags=re.IGNORECASE
        )
        normalized = []
        for part in parts:
            if not part:
                continue
            normalized.append(part.strip())
        return normalized

    def _extract_task_id(self, text: str) -> Optional[str]:
        match = self.TASK_ID_PATTERN.search(text)
        return match.group(0) if match else None

    def _guess_severity(self, text: str) -> str:
        lowered = text.lower()
        if any(word in lowered for word in ("крит", "critical", "urgent")):
            return "critical"
        if any(word in lowered for word in ("высок", "high")):
            return "high"
        if any(word in lowered for word in ("низк", "low", "не срочно")):
            return "low"
        return "medium"

    def _extract_from_free_form(self, text: str) -> Dict[str, List]:
        sentences = re.split(
            r"[.!?\n]+|,\s*(?=(?:вчера|сегодня|блок|blocker|today|yesterday))", text, flags=re.IGNORECASE
        )
        yesterday: List[Task] = []
        today: List[Task] = []
        blockers: List[Blocker] = []

        for sentence in sentences:
            cleaned = sentence.strip()
            if not cleaned:
                continue
            lowered = cleaned.lower()
            if self._is_blocker_sentence(lowered):
                if any(neg in lowered for neg in self.BLOCKER_NEGATIONS):
                    continue
                blockers.append(
                    Blocker(
                        description=cleaned,
                        related_task=self._extract_task_id(cleaned),
                        severity=self._guess_severity(cleaned),
                    )
                )
                continue
            if "вчера" in lowered or "делал" in lowered or "сделал" in lowered:
                yesterday.append(
                    Task(
                        title=self._strip_intro(cleaned),
                        task_id=self._extract_task_id(cleaned),
                        status="completed",
                    )
                )
                continue
            if "сегодня" in lowered or "план" in lowered or "сделаю" in lowered:
                today.append(
                    Task(
                        title=self._strip_intro(cleaned),
                        task_id=self._extract_task_id(cleaned),
                        status="in_progress",
                    )
                )
                continue

            # fallback: first sentence -> yesterday, second -> today
            if not yesterday:
                yesterday.append(
                    Task(
                        title=self._strip_intro(cleaned),
                        task_id=self._extract_task_id(cleaned),
                        status="completed",
                    )
                )
            else:
                today.append(
                    Task(
                        title=self._strip_intro(cleaned),
                        task_id=self._extract_task_id(cleaned),
                        status="in_progress",
                    )
                )
        return {"yesterday": yesterday, "today": today, "blockers": blockers}

    def _strip_intro(self, text: str) -> str:
        return re.sub(
            r"(?i)^(вчера|сегодня|делал|сделал|план|планирую|буду)\s*[:\-]?\s*", "", text
        ).strip()

    def _is_blocker_sentence(self, lowered_sentence: str) -> bool:
        return any(hint in lowered_sentence for hint in self.BLOCKER_HINTS)

    def _estimate_confidence(
        self,
        text: str,
        sections: Dict[str, str],
        yesterday: Sequence[Task],
        today: Sequence[Task],
        blockers: Sequence[Blocker],
    ) -> float:
        score = 0.5
        tokens = re.findall(r"\w+", text)
        if len(tokens) <= self.config.min_tokens:
            score -= self.config.short_text_penalty
        if sections:
            score += self.config.section_bonus
        if yesterday:
            score += self.config.task_bonus
        if today:
            score += self.config.task_bonus
        if blockers:
            score += self.config.blocker_bonus
        return max(0.0, min(self.config.max_confidence, score))

    def _classify_status(
        self,
        text: str,
        sections: Dict[str, str],
        yesterday: Sequence[Task],
        today: Sequence[Task],
        blockers: Sequence[Blocker],
        confidence: float,
    ) -> str:
        tokens = re.findall(r"\w+", text)
        if len(tokens) <= self.config.min_tokens:
            return "invalid"
        if not yesterday and not today and not blockers:
            return "invalid"
        if sections and yesterday and today and confidence >= self.config.valid_threshold:
            return "valid"
        return "heuristic"


def parse_daily(text: str) -> Dict:
    """Convenience function for quick use without instantiating the class."""
    parser = DailyParser()
    return parser.parse(text).to_dict()


__all__ = [
    "DailyParser",
    "parse_daily",
]
