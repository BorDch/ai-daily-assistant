"""Intent detection for daily report items.

Detects user intent from task description text (completed, in_review, will_start, etc.)
"""
from __future__ import annotations

import re
from typing import List, Optional, Tuple

from src.application.daily.models import (
    TaskIntent,
    INTENT_MARKERS,
    BlockerType,
    BlockerSeverity,
    BlockerInfo,
    SEVERITY_KEYWORDS,
    BLOCKER_TYPE_KEYWORDS,
)


# Jira key pattern: 2-10 uppercase letters, dash, 1-6 digits
JIRA_KEY_PATTERN = re.compile(r"\b([A-Z]{2,10}-\d{1,6})\b")


def detect_intent(text: str) -> TaskIntent:
    """Detect task intent from text.
    
    Args:
        text: Task description text (e.g., "закончил авторизацию")
        
    Returns:
        Detected TaskIntent
    """
    text_lower = text.lower()
    
    # Check each intent type in priority order
    # COMPLETED has highest priority (if user says "done", it's done)
    for intent in [
        TaskIntent.COMPLETED,
        TaskIntent.IN_REVIEW,
        TaskIntent.WILL_FINISH,
        TaskIntent.WILL_START,
        TaskIntent.WILL_CONTINUE,
        TaskIntent.IN_PROGRESS,
    ]:
        markers = INTENT_MARKERS.get(intent, [])
        for marker in markers:
            if marker in text_lower:
                return intent
    
    return TaskIntent.UNKNOWN


def extract_jira_keys(text: str) -> List[str]:
    """Extract Jira issue keys from text.
    
    Args:
        text: Text that may contain Jira keys (e.g., "закончил NEUR-42")
        
    Returns:
        List of unique Jira keys found
    """
    # Search in original text (keys are uppercase)
    matches = JIRA_KEY_PATTERN.findall(text)
    # Also search in uppercase version
    matches.extend(JIRA_KEY_PATTERN.findall(text.upper()))
    # Dedupe while preserving order
    seen = set()
    result = []
    for key in matches:
        key_upper = key.upper()
        if key_upper not in seen:
            seen.add(key_upper)
            result.append(key_upper)
    return result


def detect_blocker_severity(text: str) -> BlockerSeverity:
    """Detect blocker severity from text.
    
    Args:
        text: Blocker description text
        
    Returns:
        Detected BlockerSeverity
    """
    text_lower = text.lower()
    
    # Check in order of severity (critical first)
    for severity in [BlockerSeverity.CRITICAL, BlockerSeverity.HIGH, BlockerSeverity.MEDIUM]:
        keywords = SEVERITY_KEYWORDS.get(severity, [])
        for keyword in keywords:
            if keyword in text_lower:
                return severity
    
    return BlockerSeverity.LOW


def detect_blocker_type(text: str) -> BlockerType:
    """Detect blocker type from text.
    
    Args:
        text: Blocker description text
        
    Returns:
        Detected BlockerType
    """
    text_lower = text.lower()
    
    for blocker_type in [
        BlockerType.INFRASTRUCTURE,
        BlockerType.DEPENDENCY,
        BlockerType.EXTERNAL,
        BlockerType.TECHNICAL,
    ]:
        keywords = BLOCKER_TYPE_KEYWORDS.get(blocker_type, [])
        for keyword in keywords:
            if keyword in text_lower:
                return blocker_type
    
    return BlockerType.UNCLEAR


def parse_blocker(text: str) -> BlockerInfo:
    """Parse blocker text into structured BlockerInfo.
    
    Args:
        text: Blocker description text
        
    Returns:
        Parsed BlockerInfo with severity, type, and related task
    """
    severity = detect_blocker_severity(text)
    blocker_type = detect_blocker_type(text)
    
    # Extract related Jira key if mentioned
    keys = extract_jira_keys(text)
    related_task = keys[0] if keys else None
    
    # Determine if escalation is needed
    needs_escalation = severity in [BlockerSeverity.CRITICAL, BlockerSeverity.HIGH]
    
    return BlockerInfo(
        description=text,
        severity=severity,
        blocker_type=blocker_type,
        related_task_key=related_task,
        needs_escalation=needs_escalation,
    )


def analyze_missing_key(key: str, project_key: str) -> Tuple[str, str]:
    """Analyze why a Jira key might be missing.
    
    Args:
        key: The Jira key that wasn't found (e.g., "AUTH-42")
        project_key: The configured project key (e.g., "NEUR")
        
    Returns:
        Tuple of (reason_code, human_readable_message)
    """
    key_prefix = key.split("-")[0] if "-" in key else key
    
    if key_prefix != project_key:
        return (
            "wrong_project",
            f"Задача {key} не найдена в доске Jira"
        )
    
    return (
        "truly_missing",
        f"Задача {key} не найдена в доске Jira"
    )


def get_expected_status_category(intent: TaskIntent) -> Optional[str]:
    """Get expected Jira status category for an intent.
    
    Args:
        intent: The detected task intent
        
    Returns:
        Expected status category ("new", "indeterminate", "done") or None
    """
    if intent == TaskIntent.COMPLETED:
        return "done"
    elif intent in [TaskIntent.IN_PROGRESS, TaskIntent.IN_REVIEW]:
        return "indeterminate"
    elif intent == TaskIntent.WILL_START:
        return "new"  # Expected to be in To Do
    
    return None


def check_status_mismatch(intent: TaskIntent, jira_status_category: str) -> Optional[str]:
    """Check if there's a mismatch between intent and Jira status.
    
    Args:
        intent: Detected intent from report text
        jira_status_category: Actual Jira status category
        
    Returns:
        Mismatch description or None if no mismatch
    """
    expected = get_expected_status_category(intent)
    
    if expected is None:
        return None
    
    # COMPLETED should be "done"
    if intent == TaskIntent.COMPLETED and jira_status_category != "done":
        return f"Вы написали 'закончил', но в Jira статус не Done"
    
    # WILL_START should be "new" (To Do)
    if intent == TaskIntent.WILL_START and jira_status_category == "done":
        return f"Вы планируете начать задачу, но она уже закрыта в Jira"
    
    return None


__all__ = [
    "detect_intent",
    "extract_jira_keys",
    "detect_blocker_severity",
    "detect_blocker_type",
    "parse_blocker",
    "analyze_missing_key",
    "get_expected_status_category",
    "check_status_mismatch",
    "JIRA_KEY_PATTERN",
]
