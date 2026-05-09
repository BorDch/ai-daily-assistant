"""Match Tasks to Jira Use Case."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from src.domain.entities.daily_report import Task
from src.domain.ports.gateways import IJiraGateway, ILLMGateway, JiraIssue, TaskMatch
from src.domain.value_objects import JiraKey, Confidence


@dataclass
class MatchTasksRequest:
    """Request DTO for matching tasks to Jira."""
    team_id: str
    user_id: str
    tasks: List[str]  # Task titles/descriptions
    jira_account_id: Optional[str] = None
    board_id: Optional[int] = None


@dataclass
class MatchTasksResponse:
    """Response DTO for match tasks use case."""
    matches: List[TaskMatch] = field(default_factory=list)
    needs_confirmation: bool = False


class MatchTasksToJiraUseCase:
    """Use case for matching daily report tasks to Jira issues.
    
    Implements the matching strategy from task.md:
    1. Extract Jira keys directly from text (100% confidence)
    2. If no key, get candidates from Jira (assignee, sprint, project)
    3. Use LLM to rerank and select best match
    4. If confidence < threshold, request user confirmation
    """
    
    CONFIDENCE_THRESHOLD = 0.65
    
    def __init__(
        self,
        jira_gateway: IJiraGateway,
        llm_gateway: Optional[ILLMGateway] = None,
    ):
        self.jira_gateway = jira_gateway
        self.llm_gateway = llm_gateway
    
    def execute(self, request: MatchTasksRequest) -> MatchTasksResponse:
        """Execute the use case."""
        matches = []
        
        for task_text in request.tasks:
            match = self._match_single_task(
                task_text=task_text,
                jira_account_id=request.jira_account_id,
                board_id=request.board_id,
            )
            matches.append(match)
        
        needs_confirmation = any(m.needs_confirmation for m in matches)
        
        return MatchTasksResponse(
            matches=matches,
            needs_confirmation=needs_confirmation,
        )
    
    def _match_single_task(
        self,
        task_text: str,
        jira_account_id: Optional[str],
        board_id: Optional[int],
    ) -> TaskMatch:
        """Match a single task to Jira issues."""
        
        # Step 1: Extract Jira keys directly from text
        direct_keys = JiraKey.extract_from_text(task_text)
        if direct_keys:
            # Verify the key exists
            for key in direct_keys:
                issue = self.jira_gateway.get_issue(str(key))
                if issue:
                    return TaskMatch(
                        report_text=task_text,
                        matched_key=key,
                        confidence=Confidence(1.0),
                        match_type="exact",
                        needs_confirmation=False,
                    )
        
        # Step 2: Get candidates from Jira
        candidates = self._get_candidates(jira_account_id, board_id)
        if not candidates:
            return TaskMatch(
                report_text=task_text,
                match_type="none",
            )
        
        # Step 3: Use LLM to match (if available)
        if self.llm_gateway:
            match = self.llm_gateway.match_task_to_issues(task_text, candidates)
            
            # Step 4: Determine if confirmation needed
            if match.matched_key and match.confidence < self.CONFIDENCE_THRESHOLD:
                match.needs_confirmation = True
                match.candidates = candidates[:5]
            
            return match
        
        # No LLM - return candidates for manual selection
        return TaskMatch(
            report_text=task_text,
            match_type="none",
            candidates=candidates[:5],
            needs_confirmation=True,
        )
    
    def _get_candidates(
        self,
        jira_account_id: Optional[str],
        board_id: Optional[int],
        max_candidates: int = 30,
    ) -> List[JiraIssue]:
        """Get candidate issues from Jira."""
        candidates = []
        
        # Get sprint issues if board configured
        if board_id:
            sprint_issues = self.jira_gateway.get_sprint_issues(board_id)
            candidates.extend(sprint_issues)
        
        # Prioritize user's assigned tasks
        if jira_account_id and candidates:
            user_tasks = [c for c in candidates if c.assignee_account_id == jira_account_id]
            other_tasks = [c for c in candidates if c.assignee_account_id != jira_account_id]
            candidates = user_tasks + other_tasks
        
        return candidates[:max_candidates]


__all__ = ["MatchTasksToJiraUseCase", "MatchTasksRequest", "MatchTasksResponse"]
