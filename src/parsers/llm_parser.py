from __future__ import annotations

import json
import re
import time
from typing import Dict, List, Optional, Sequence, Tuple

from src.clients.qwen_client import QwenClient
from src.models import Blocker, ParseResult, Task
from src.parsers.heuristic_parser import DailyParser


PROMPT_TEMPLATE = """Ты — парсер ежедневных отчётов разработки.

ЗАДАЧА:
Разобрать один отчёт и вернуть ТОЛЬКО один JSON-объект строго по схеме.

Пример структуры (это пример, значения внутри можно менять):

{
  "tasks_yesterday": [
    {
      "title": "интеграция авторизации PROJ-42",
      "task_id": "PROJ-42",
      "status": "completed"
    }
  ],
  "tasks_today": [
    {
      "title": "обработка ошибок PROJ-21",
      "task_id": "PROJ-21",
      "status": "in_progress"
    }
  ],
  "blockers": [],
  "confidence": 0.87,
  "parse_status": "valid"
}

Пример с блокером (ТОЛЬКО если блокер ЯВНО указан в тексте):

{
  "blockers": [
    {
      "description": "ждём ответа от DevOps по доступу к серверу",
      "related_task": null,
      "severity": "medium"
    }
  ]
}

ОБЯЗАТЕЛЬНЫЕ ТРЕБОВАНИЯ:
1. Выведи ТОЛЬКО ОДИН JSON-объект. Никакого текста до или после, никаких комментариев.
2. Не используй ```json или другие разметки — только чистый JSON.
3. JSON должен быть валидным: двойные кавычки, корректные запятые, без висящих запятых.
4. Не добавляй поля, которых нет в схеме. Не меняй названия полей.
5. Если какой-то информации нет в отчёте — не придумывай её. Используй пустой список [] или null.

ЛОГИКА ПАРСИНГА:

[1] tasks_yesterday и tasks_today
- Каждое отдельное действие = отдельный объект в списке.
- "title" — короткое описание действия БЕЗ вводных слов ("делал", "сделал", "планирую", "буду", "начну" и т.п.).
- Если в тексте есть ключ задачи вида ABC-123 (буквы/цифры, дефис), запиши его в "task_id".
- НЕЛЬЗЯ придумывать task_id, которого нет в тексте.
- Если у задачи есть task_id, ДОБАВЬ его в конец "title" через пробел.
  Пример: "интеграция авторизации AUTH-42".
- Если у задачи нет task_id — используй "task_id": null.
- Для tasks_yesterday статус ВСЕГДА "completed".
- Для tasks_today статус ВСЕГДА "in_progress".
- Если в тексте нет явных задач за вчера — "tasks_yesterday": [].
- Если в тексте нет явных задач на сегодня — "tasks_today": [].

[2] blockers
- Блокер — это проблема, мешающая работе (нет доступа, сломался стенд, не хватает данных и т.п.).
- "description" — ДОСЛОВНАЯ цитата проблемы из отчёта, без перефразирования.
- НЕЛЬЗЯ придумывать блокеры, которых нет в тексте.
- Если явно сказано "блокеров нет", "нет блокеров", "нет проблем", "no blockers" и т.п. → "blockers": [].
- "related_task":
  - если в описании блокера есть ссылка на задачу вида ABC-123 → укажи её,
  - если нет прямой ссылки → "related_task": null.
- "severity":
  - "critical" — блокирует работу или релиз целиком,
  - "high"     — сильно замедляет работу по важной задаче,
  - "medium"   — мешает, но есть обходные пути,
  - "low"      — мелкая помеха, почти не влияет.

[3] confidence
- Число от 0.0 до 1.0.
- Оцени уверенность в том, что ты корректно понял задачи и блокеры.
- Если отчёт очень короткий, непонятный или не по теме → не выше 0.3.
- Если формат понятный ("Вчера"/"Сегодня"/"Блокеры") и всё очевидно → 0.8–1.0.
- Не пиши всегда одно и то же значение, подстраивай confidence под качество и полноту информации.

[4] parse_status
- "valid":
  - есть и блок "Вчера" и блок "Сегодня" (например "Вчера:" / "Сегодня:" или "Yesterday:" / "Today:" или "Yesterday -"/"Today -"/"Сегодня -"),
  - И при этом корректно распознаны задачи за вчера и за сегодня (списки не пустые, если в тексте они есть).
- "heuristic":
  - задачи и/или блокеры найдены, но без чётких структурированных блоков,
  - или есть только один из блоков ("Вчера" без "Сегодня" и наоборот),
  - или формат нестандартный, но смысл ясен.
- "invalid":
  - нет ни одной задачи и ни одного блокера,
  - или текст слишком короткий (меньше 4 осмысленных слов),
  - или это просто стикер/эмодзи/одно слово "ok"/"done" без контекста.

ОТДЕЛЬНЫЕ СЛУЧАИ:
- Если весь текст — эмодзи, одно слово ("ok", "done", "ок") или совсем непонятный мусор:
  - "tasks_yesterday": [],
  - "tasks_today": [],
  - "blockers": [],
  - "confidence": не выше 0.3,
  - "parse_status": "invalid".
- Если есть только блок "Вчера", но нет "Сегодня":
  - заполни только "tasks_yesterday",
  - "tasks_today": [],
  - "parse_status": "heuristic".
- Если явно сказано "Блокеров нет" или аналогичная фраза:
  - "blockers": [] даже при длинном отчёте.

ИТОГ:
1. Разбери отчёт по правилам выше.
2. Верни РОВНО ОДИН валидный JSON-объект по указанной схеме.
3. Не добавляй текст до или после JSON.

Отчёт:
%s
"""



class LLMDailyParser:
    """
    Парсер, который пытается распарсить отчёт через Qwen (LLM) и при ошибках может
   fallback'иться на эвристику.
    """

    def __init__(
        self,
        client: Optional[QwenClient] = None,
        fallback: Optional[DailyParser] = None,
    ):
        self.client = client or QwenClient()
        self.fallback = fallback or DailyParser()

    def parse(self, text: str, debug_logger=None) -> ParseResult:
        prompt = PROMPT_TEMPLATE.strip() % text.strip()
        raw_output = None
        http_status = None
        start_ts = time.time()
        json_debug = {"json_block": None, "candidates_count": 0, "failure_reason": None}
        try:
            http_status, raw_output = self.client.infer(prompt)
            payload, json_debug = self._extract_payload(raw_output)
        except Exception as exc:  # noqa: BLE001
            if debug_logger:
                debug_logger.error(
                    {"event": "llm_error", "error": str(exc), "prompt_preview": prompt[:200]}
                )
            json_debug["failure_reason"] = "network_error"
            payload = None

        latency_ms = int((time.time() - start_ts) * 1000)

        if debug_logger:
            debug_logger.info(
                {
                    "event": "llm_call",
                    "http_status": http_status,
                    "prompt": prompt,
                    "raw_output": raw_output,
                    "json_extracted": bool(json_debug.get("json_block")),
                    "json_block_length": len(json_debug["json_block"]) if json_debug.get("json_block") else 0,
                    "json_candidates_count": json_debug.get("candidates_count", 0),
                    "parse_failure_reason": json_debug.get("failure_reason"),
                    "response_length": len(raw_output) if raw_output else 0,
                    "llm_latency_ms": latency_ms,
                }
            )

        if not payload:
            result = self.fallback.parse(text)
            result.llm_fallback = True
            result.fallback_reason = json_debug.get("failure_reason") or "empty_response"
            result.llm_latency_ms = latency_ms
            return result

        result = self._build_result(payload, original_text=text)
        self._postprocess_short_and_negations(text, result)
        if result.parse_status == "invalid" and (
            result.tasks_yesterday or result.tasks_today or result.blockers
        ):
            result.parse_status = self._infer_status(
                result.tasks_yesterday, result.tasks_today, result.blockers, result.confidence
            )
        result.llm_fallback = False
        result.fallback_reason = None
        result.llm_latency_ms = latency_ms
        return result

    def _extract_payload(self, raw_output: str) -> Tuple[Optional[Dict], Dict]:
        generated = self._extract_generated_text(raw_output)
        json_block, candidates_count = self._extract_json_block(generated)
        debug = {
            "json_block": json_block,
            "candidates_count": candidates_count,
            "failure_reason": None,
        }
        if not json_block:
            debug["failure_reason"] = "no_json"
            return None, debug
        try:
            return json.loads(json_block), debug
        except json.JSONDecodeError:
            debug["failure_reason"] = "invalid_json"
            return None, debug

    def _extract_generated_text(self, raw_output: str) -> str:
        try:
            parsed = json.loads(raw_output)
            if (
                isinstance(parsed, list)
                and parsed
                and isinstance(parsed[0], dict)
                and "generated_text" in parsed[0]
            ):
                return parsed[0]["generated_text"]
            if isinstance(parsed, dict):
                if "generated_text" in parsed:
                    return parsed["generated_text"]
                choices = parsed.get("choices")
                if isinstance(choices, list) and choices:
                    first = choices[0] or {}
                    if isinstance(first, dict):
                        message = first.get("message") or {}
                        if isinstance(message, dict) and "content" in message:
                            return message["content"]
                        if "text" in first:
                            return first["text"]
        except json.JSONDecodeError:
            pass
        return raw_output

    def _extract_json_block(self, text: str) -> Tuple[Optional[str], int]:
        depth = 0
        start = None
        candidates = []
        for idx, ch in enumerate(text):
            if ch == "{":
                if depth == 0:
                    start = idx
                depth += 1
            elif ch == "}":
                if depth == 0:
                    continue
                depth -= 1
                if depth == 0 and start is not None:
                    block = text[start : idx + 1]
                    candidates.append(block)
                    start = None

        if not candidates:
            return None, 0
        for candidate in reversed(candidates):
            if "tasks_yesterday" not in candidate and "tasks_today" not in candidate:
                continue
            try:
                json.loads(candidate)
                return candidate, len(candidates)
            except json.JSONDecodeError:
                continue
        return None, len(candidates)

    def _build_result(self, payload: Dict, original_text: str) -> ParseResult:
        tasks_yesterday = self._load_tasks(payload.get("tasks_yesterday", []), "completed")
        tasks_today = self._load_tasks(payload.get("tasks_today", []), "in_progress")
        blockers = self._load_blockers(payload.get("blockers", []))

        confidence = self._normalize_confidence(payload.get("confidence"))
        parse_status = self._normalize_status(
            payload.get("parse_status"),
            tasks_yesterday,
            tasks_today,
            blockers,
            confidence,
            original_text,
        )

        return ParseResult(
            tasks_yesterday=tasks_yesterday,
            tasks_today=tasks_today,
            blockers=blockers,
            confidence=confidence,
            parse_status=parse_status,
        )

    def _load_tasks(self, raw_tasks: Sequence[Dict], default_status: str) -> List[Task]:
        tasks: List[Task] = []
        for item in raw_tasks:
            title = (item.get("title") or "").strip()
            if not title:
                continue
            task_id = (item.get("task_id") or "").strip()
            if task_id and not re.search(re.escape(task_id), title, re.IGNORECASE):
                title = f"{title} {task_id}"
            status = (item.get("status") or default_status).strip() or default_status
            tasks.append(
                Task(
                    title=title,
                    task_id=task_id or None,
                    status=status,
                )
            )
        return tasks

    def _load_blockers(self, raw_blockers: Sequence[Dict]) -> List[Blocker]:
        blockers: List[Blocker] = []
        for item in raw_blockers:
            desc = item.get("description", "").strip()
            if not desc:
                continue
            blockers.append(
                Blocker(
                    description=desc,
                    related_task=item.get("related_task"),
                    severity=item.get("severity", "medium"),
                )
            )
        return blockers

    def _normalize_confidence(self, value: Optional[float]) -> float:
        try:
            conf = float(value)
        except (TypeError, ValueError):
            conf = 0.75
        return max(0.0, min(1.0, conf))

    def _normalize_status(
        self,
        status: Optional[str],
        yesterday: Sequence[Task],
        today: Sequence[Task],
        blockers: Sequence[Blocker],
        confidence: float,
        original_text: str,
    ) -> str:
        status_lower = (status or "").lower()
        has_structured_sections = bool(
            re.search(r"(вчера|yesterday)\s*[:\-—]", original_text, re.IGNORECASE)
            and re.search(r"(сегодня|today)\s*[:\-—]", original_text, re.IGNORECASE)
        )
        if has_structured_sections and yesterday and today:
            return "valid"
        if yesterday or today or blockers:
            return "heuristic"
        if status_lower in ("valid", "heuristic", "invalid"):
            return status_lower
        return "invalid"

    def _infer_status(
        self,
        yesterday: Sequence[Task],
        today: Sequence[Task],
        blockers: Sequence[Blocker],
        confidence: float,
    ) -> str:
        if confidence < 0.5 or (not yesterday and not today and not blockers):
            return "invalid"
        if yesterday and today:
            return "valid"
        return "heuristic"

    def _postprocess_short_and_negations(self, original_text: str, result: ParseResult) -> None:
        tokens = re.findall(r"\w+", original_text)
        text_lower = original_text.lower()

        # Явные маркеры отсутствия блокеров
        no_blockers_markers = (
            "блокеров нет",
            "нет блокеров",
            "нет никаких блокеров",
            "no blockers",
            "no blocker",
        )
        if any(mark in text_lower for mark in no_blockers_markers):
            result.blockers = []

        # Убираем блокеры, которые сами являются отрицаниями
        negations = {"нет", "отсутствует", "отсутствуют", "no", "none"}
        filtered_blockers = []
        for blk in result.blockers:
            if blk.description.strip().lower() in negations:
                continue
            filtered_blockers.append(blk)
        result.blockers = filtered_blockers

        # Короткий текст — инвалидируем результат
        if len(tokens) < 4:
            result.tasks_yesterday = []
            result.tasks_today = []
            result.blockers = []
            result.parse_status = "invalid"
            result.confidence = min(result.confidence, 0.5)


__all__ = ["LLMDailyParser", "PROMPT_TEMPLATE"]
