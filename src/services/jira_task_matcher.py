"""Jira Task Matcher Service.

Matches daily report items to Jira issues using:
1. Direct key extraction (NEUR-123 pattern) - 100% confidence
2. Candidate fetching from Jira (assignee, sprint, project)
3. LLM-based reranking with confidence scores
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Dict, List, Optional, Tuple

from src.clients.qwen_client import QwenClient
from src.services.jira_integration_service import JiraIntegrationService

logger = logging.getLogger("bot.jira_matcher")


# Jira key pattern: 2-6 uppercase letters, dash, 1-5 digits
JIRA_KEY_PATTERN = re.compile(r"\b([A-Z]{2,6}-\d{1,5})\b")

# Confidence threshold for auto-linking
CONFIDENCE_THRESHOLD = 0.65


@dataclass
class JiraCandidate:
    """A Jira issue candidate for matching."""
    key: str
    summary: str
    status: str
    assignee: Optional[str] = None
    due_date: Optional[str] = None
    priority: Optional[str] = None
    labels: List[str] = field(default_factory=list)


@dataclass
class MatchResult:
    """Result of matching a report item to Jira issues."""
    report_text: str
    matched_key: Optional[str] = None
    confidence: float = 0.0
    match_type: str = "none"  # "exact", "llm", "none"
    candidates: List[JiraCandidate] = field(default_factory=list)
    needs_confirmation: bool = False


class JiraTaskMatcher:
    """Service for matching daily report items to Jira issues."""

    def __init__(
        self,
        jira_service: JiraIntegrationService,
        llm_client: Optional[QwenClient] = None,
        cache_enabled: bool = True,
    ):
        self.jira_service = jira_service
        self.llm_client = llm_client or QwenClient()
        self.cache_enabled = cache_enabled
        # Simple in-memory cache: {hash: (date, result)}
        self._cache: Dict[str, Tuple[date, MatchResult]] = {}

    def match_report_item(
        self,
        team_key: str,
        user_id: str,
        report_text: str,
        jira_account_id: Optional[str] = None,
    ) -> MatchResult:
        """Match a single report item to Jira issues.
        
        Args:
            team_key: Team identifier
            user_id: Telegram user ID
            report_text: Text of the report item (e.g., "делал кнопку времени")
            jira_account_id: User's linked Jira account ID (for assignee filtering)
            
        Returns:
            MatchResult with matched issue key and confidence
        """
        # Check cache first
        cache_key = self._cache_key(user_id, report_text)
        if self.cache_enabled:
            cached = self._get_cached(cache_key)
            if cached:
                logger.debug("cache_hit: %s", cache_key[:16])
                return cached

        # Step 1: Extract Jira keys directly from text
        direct_keys = self._extract_jira_keys(report_text)
        if direct_keys:
            # Verify the key exists in Jira
            for key in direct_keys:
                if self._verify_issue_exists(team_key, key):
                    result = MatchResult(
                        report_text=report_text,
                        matched_key=key,
                        confidence=1.0,
                        match_type="exact",
                    )
                    self._set_cached(cache_key, result)
                    logger.info("exact_match: %s -> %s", report_text[:30], key)
                    return result

        # Step 2: Get candidates from Jira
        candidates = self._get_candidates(team_key, jira_account_id)
        if not candidates:
            logger.info("no_candidates: %s", report_text[:30])
            return MatchResult(report_text=report_text, match_type="none")

        # Step 3: LLM-based matching
        result = self._llm_match(report_text, candidates)
        
        # Determine if confirmation is needed
        if result.matched_key and result.confidence < CONFIDENCE_THRESHOLD:
            result.needs_confirmation = True
            result.candidates = candidates[:5]  # Top 5 for user selection
        
        self._set_cached(cache_key, result)
        return result

    def match_report_items(
        self,
        team_key: str,
        user_id: str,
        items: List[str],
        jira_account_id: Optional[str] = None,
    ) -> List[MatchResult]:
        """Match multiple report items to Jira issues."""
        results = []
        for item in items:
            if item.strip():
                result = self.match_report_item(team_key, user_id, item, jira_account_id)
                results.append(result)
        return results

    def _extract_jira_keys(self, text: str) -> List[str]:
        """Extract Jira issue keys from text (e.g., NEUR-123)."""
        matches = JIRA_KEY_PATTERN.findall(text.upper())
        # Also check original case
        matches.extend(JIRA_KEY_PATTERN.findall(text))
        return list(dict.fromkeys(matches))  # Dedupe while preserving order

    def _verify_issue_exists(self, team_key: str, issue_key: str) -> bool:
        """Verify that an issue exists in Jira."""
        try:
            status = self.jira_service.get_issue_status(team_key, issue_key)
            return status is not None
        except Exception:
            return False

    def _get_candidates(
        self,
        team_key: str,
        jira_account_id: Optional[str] = None,
        max_candidates: int = 30,
    ) -> List[JiraCandidate]:
        """Get candidate issues from Jira.
        
        Priority:
        1. Issues assigned to user in active sprint
        2. All issues in active sprint
        3. Open issues in project
        """
        candidates = []
        
        # Get sprint tasks
        sprint_tasks = self.jira_service.get_sprint_tasks(team_key)
        
        for task in sprint_tasks:
            candidate = JiraCandidate(
                key=task.get("key", ""),
                summary=task.get("summary", ""),
                status=task.get("status", ""),
                assignee=task.get("assignee", ""),
                priority=task.get("priority", ""),
            )
            candidates.append(candidate)
        
        # If user has linked Jira account, prioritize their tasks
        if jira_account_id:
            user_tasks = [c for c in candidates if c.assignee]
            other_tasks = [c for c in candidates if not c.assignee or c not in user_tasks]
            candidates = user_tasks + other_tasks
        
        return candidates[:max_candidates]

    def _llm_match(self, report_text: str, candidates: List[JiraCandidate]) -> MatchResult:
        """Use LLM to match report text to best candidate."""
        if not candidates:
            return MatchResult(report_text=report_text, match_type="none")

        # Build prompt
        prompt = self._build_match_prompt(report_text, candidates)
        
        try:
            http_status, raw_output = self.llm_client.infer(prompt)
            result = self._parse_llm_response(raw_output, report_text, candidates)
            logger.info(
                "llm_match: text='%s' -> key=%s conf=%.2f",
                report_text[:30],
                result.matched_key,
                result.confidence,
            )
            return result
        except Exception as e:
            logger.error("llm_match_error: %s", e)
            return MatchResult(
                report_text=report_text,
                match_type="none",
                candidates=candidates[:5],
                needs_confirmation=True,
            )

    def _build_match_prompt(self, report_text: str, candidates: List[JiraCandidate]) -> str:
        """Build prompt for LLM matching."""
        candidates_text = "\n".join([
            f"- {c.key}: {c.summary} (статус: {c.status}, исполнитель: {c.assignee or 'не назначен'})"
            for c in candidates
        ])
        
        return f"""Ты — ассистент для сопоставления текста отчёта с задачами Jira.

ЗАДАЧА:
Определи, к какой задаче из списка относится строка отчёта.

СТРОКА ОТЧЁТА:
"{report_text}"

СПИСОК ЗАДАЧ JIRA:
{candidates_text}

ПРАВИЛА:
1. Если строка отчёта явно относится к одной из задач — верни её ключ и уверенность 0.7-1.0
2. Если есть похожая задача, но не уверен — верни ключ и уверенность 0.4-0.7
3. Если ни одна задача не подходит — верни null и уверенность 0.0
4. Не придумывай задачи, которых нет в списке

ФОРМАТ ОТВЕТА (только JSON):
{{"matched_key": "NEUR-123" или null, "confidence": 0.85, "reason": "краткое объяснение"}}

Ответ:"""

    def _parse_llm_response(
        self,
        raw_output: str,
        report_text: str,
        candidates: List[JiraCandidate],
    ) -> MatchResult:
        """Parse LLM response and extract match result."""
        try:
            # Extract JSON from response
            generated = self._extract_generated_text(raw_output)
            json_match = re.search(r'\{[^{}]*\}', generated)
            if not json_match:
                return MatchResult(report_text=report_text, match_type="none")
            
            json_str = json_match.group()
            
            # Try to fix common LLM JSON issues (unquoted keys)
            try:
                data = json.loads(json_str)
            except json.JSONDecodeError:
                # Try fixing unquoted keys: {key: "value"} -> {"key": "value"}
                fixed_json = re.sub(r'(\{|,)\s*(\w+)\s*:', r'\1"\2":', json_str)
                # Fix unquoted null
                fixed_json = fixed_json.replace(': null', ': null').replace(':null', ': null')
                try:
                    data = json.loads(fixed_json)
                except json.JSONDecodeError:
                    return MatchResult(report_text=report_text, match_type="none")
            
            matched_key = data.get("matched_key")
            confidence = float(data.get("confidence", 0.0))
            
            # Validate matched key is in candidates
            if matched_key:
                valid_keys = {c.key for c in candidates}
                if matched_key not in valid_keys:
                    matched_key = None
                    confidence = 0.0
            
            return MatchResult(
                report_text=report_text,
                matched_key=matched_key,
                confidence=confidence,
                match_type="llm" if matched_key else "none",
                candidates=candidates[:5] if confidence < CONFIDENCE_THRESHOLD else [],
                needs_confirmation=matched_key is not None and confidence < CONFIDENCE_THRESHOLD,
            )
        except (json.JSONDecodeError, ValueError, KeyError) as e:
            logger.warning("llm_parse_error: %s", e)
            return MatchResult(report_text=report_text, match_type="none")

    def _extract_generated_text(self, raw_output: str) -> str:
        """Extract generated text from LLM response."""
        try:
            parsed = json.loads(raw_output)
            if isinstance(parsed, dict):
                choices = parsed.get("choices", [])
                if choices and isinstance(choices[0], dict):
                    message = choices[0].get("message", {})
                    if isinstance(message, dict) and "content" in message:
                        return message["content"]
            return raw_output
        except json.JSONDecodeError:
            return raw_output

    def _cache_key(self, user_id: str, text: str) -> str:
        """Generate cache key from user ID and text."""
        content = f"{user_id}:{text}"
        return hashlib.md5(content.encode()).hexdigest()

    def _get_cached(self, key: str) -> Optional[MatchResult]:
        """Get cached result if still valid (same day)."""
        if key in self._cache:
            cached_date, result = self._cache[key]
            if cached_date == date.today():
                return result
            else:
                del self._cache[key]
        return None

    def _set_cached(self, key: str, result: MatchResult) -> None:
        """Cache result for today."""
        self._cache[key] = (date.today(), result)

    def clear_cache(self) -> None:
        """Clear the match cache."""
        self._cache.clear()


__all__ = ["JiraTaskMatcher", "JiraCandidate", "MatchResult", "CONFIDENCE_THRESHOLD"]
