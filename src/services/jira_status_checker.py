"""Service for verifying task statuses between daily reports and Jira."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional

from src.domain.models import ParseResult, Task

logger = logging.getLogger("bot.jira_status_checker")


class MismatchType(str, Enum):
    """Types of status mismatches between daily and Jira."""
    STATUS_DONE_NOT_DONE = "status_done_not_done"  # Said done, but Jira not Done
    STATUS_STARTED_ALREADY_DONE = "status_started_done"  # Said starting, but Jira already Done
    STATUS_STARTED_TODO = "status_started_todo"  # Said working, but Jira still To Do
    OUT_OF_SPRINT = "out_of_sprint"  # Task not in active sprint
    ASSIGNEE_MISMATCH = "assignee_mismatch"  # Assigned to someone else
    NOT_FOUND = "not_found"  # Task not found in Jira


@dataclass
class TaskVerification:
    """Result of verifying a single task against Jira."""
    task_id: str
    task_title: str
    reported_status: str  # What user said: "done", "in_progress", "starting"
    jira_status: Optional[str] = None  # Jira statusCategory: "To Do", "In Progress", "Done"
    jira_status_name: Optional[str] = None  # Actual status name
    jira_assignee: Optional[str] = None
    jira_sprint: Optional[str] = None
    in_active_sprint: bool = True
    mismatch_type: Optional[MismatchType] = None
    mismatch_message: Optional[str] = None
    
    @property
    def has_mismatch(self) -> bool:
        return self.mismatch_type is not None


@dataclass
class StatusCheckResult:
    """Result of checking all tasks in a daily report."""
    user_id: str
    team_id: str
    verifications: List[TaskVerification] = field(default_factory=list)
    
    @property
    def mismatches(self) -> List[TaskVerification]:
        return [v for v in self.verifications if v.has_mismatch]
    
    @property
    def has_mismatches(self) -> bool:
        return len(self.mismatches) > 0
    
    @property
    def critical_mismatches(self) -> List[TaskVerification]:
        """Mismatches that are critical (status problems, not just warnings)."""
        critical_types = {
            MismatchType.STATUS_DONE_NOT_DONE,
            MismatchType.STATUS_STARTED_ALREADY_DONE,
        }
        return [v for v in self.mismatches if v.mismatch_type in critical_types]
    
    def to_dict(self) -> Dict:
        return {
            "user_id": self.user_id,
            "team_id": self.team_id,
            "total_verified": len(self.verifications),
            "mismatches_count": len(self.mismatches),
            "mismatches": [
                {
                    "task_id": v.task_id,
                    "reported_status": v.reported_status,
                    "jira_status": v.jira_status,
                    "mismatch_type": v.mismatch_type.value if v.mismatch_type else None,
                    "message": v.mismatch_message,
                }
                for v in self.mismatches
            ],
        }


class JiraStatusChecker:
    """
    Checks task statuses in Jira against what user reported in daily.
    
    Detects mismatches like:
    - User said "done" but Jira shows In Progress
    - User said "starting" but task already Done in Jira
    - Task is not in active sprint (working on backlog)
    - Task assigned to someone else
    """
    
    def __init__(self, jira_integration_service):
        """
        Args:
            jira_integration_service: JiraIntegrationService instance for API calls
        """
        self.jira_service = jira_integration_service
    
    def check_report(
        self,
        team_id: str,
        user_id: str,
        parsed: ParseResult,
        user_jira_account_id: Optional[str] = None,
    ) -> StatusCheckResult:
        """
        Verify all tasks from a daily report against Jira.
        
        Args:
            team_id: Team key
            user_id: Telegram user ID
            parsed: Parsed daily report
            user_jira_account_id: User's Jira accountId for assignee check
            
        Returns:
            StatusCheckResult with all verifications and mismatches
        """
        result = StatusCheckResult(user_id=user_id, team_id=team_id)
        
        # Get Jira client for this team
        client = self.jira_service.get_jira_client(team_id)
        if not client:
            logger.warning(f"No Jira client for team {team_id}")
            return result
        
        # Get active sprint info for scope checking
        config = self.jira_service.get_team_config(team_id)
        active_sprint_issues = set()
        if config and config.board_id:
            try:
                sprint = client.get_active_sprint(config.board_id)
                if sprint:
                    issues = client.get_sprint_issues(sprint.get("id"))
                    active_sprint_issues = {i.get("key") for i in issues}
            except Exception as e:
                logger.warning(f"Failed to get sprint issues: {e}")
        
        # Check yesterday's tasks (usually marked as done or in progress)
        for task in parsed.tasks_yesterday:
            verification = self._verify_task(
                client=client,
                task=task,
                reported_section="yesterday",
                active_sprint_issues=active_sprint_issues,
                user_jira_account_id=user_jira_account_id,
            )
            if verification:
                result.verifications.append(verification)
        
        # Check today's tasks (usually starting or continuing)
        for task in parsed.tasks_today:
            verification = self._verify_task(
                client=client,
                task=task,
                reported_section="today",
                active_sprint_issues=active_sprint_issues,
                user_jira_account_id=user_jira_account_id,
            )
            if verification:
                result.verifications.append(verification)
        
        if result.mismatches:
            logger.info(
                f"Found {len(result.mismatches)} mismatches for user {user_id}: "
                f"{[m.mismatch_type.value for m in result.mismatches]}"
            )
        
        return result
    
    def _verify_task(
        self,
        client,
        task: Task,
        reported_section: str,
        active_sprint_issues: set,
        user_jira_account_id: Optional[str],
    ) -> Optional[TaskVerification]:
        """Verify a single task against Jira."""
        
        # Skip tasks without ID - can't verify
        if not task.task_id:
            return None
        
        task_id = task.task_id.upper()
        reported_status = self._normalize_reported_status(task.status, reported_section)
        
        verification = TaskVerification(
            task_id=task_id,
            task_title=task.title,
            reported_status=reported_status,
        )
        
        try:
            # Get issue from Jira
            issue = client.get_issue(task_id, fields=["status", "assignee", "sprint"])
            if not issue:
                verification.mismatch_type = MismatchType.NOT_FOUND
                verification.mismatch_message = f"Задача {task_id} не найдена в Jira"
                return verification
            
            fields = issue.get("fields", {})
            
            # Extract status
            status_obj = fields.get("status", {})
            verification.jira_status_name = status_obj.get("name", "Unknown")
            verification.jira_status = status_obj.get("statusCategory", {}).get("name", "Unknown")
            
            # Extract assignee
            assignee = fields.get("assignee")
            if assignee:
                verification.jira_assignee = assignee.get("accountId")
            
            # Check if in active sprint
            if active_sprint_issues and task_id not in active_sprint_issues:
                verification.in_active_sprint = False
            
            # Detect mismatches
            self._detect_mismatch(verification, reported_status, user_jira_account_id)
            
        except Exception as e:
            logger.warning(f"Error verifying task {task_id}: {e}")
            verification.mismatch_type = MismatchType.NOT_FOUND
            verification.mismatch_message = f"Ошибка проверки {task_id}"
        
        return verification
    
    def _normalize_reported_status(self, status: str, section: str) -> str:
        """
        Normalize the reported status based on what user said and which section.
        
        Args:
            status: Task status from parser
            section: "yesterday" or "today"
            
        Returns:
            Normalized status: "done", "in_progress", "starting"
        """
        status_lower = status.lower() if status else ""
        
        # Explicit done indicators
        if any(word in status_lower for word in ["done", "готово", "завершил", "закончил", "сделал", "выполнил"]):
            return "done"
        
        # Today's tasks are usually "starting" or "continuing"
        if section == "today":
            if any(word in status_lower for word in ["начну", "начинаю", "планирую", "буду"]):
                return "starting"
            return "in_progress"
        
        # Yesterday's tasks without explicit done are "in_progress"
        if section == "yesterday":
            if any(word in status_lower for word in ["продолжал", "работал", "делал"]):
                return "in_progress"
            # If mentioned in yesterday, likely done or significant progress
            return "done"
        
        return "in_progress"
    
    def _detect_mismatch(
        self,
        verification: TaskVerification,
        reported_status: str,
        user_jira_account_id: Optional[str],
    ) -> None:
        """Detect and set mismatch type and message."""
        
        jira_category = verification.jira_status
        
        # 1. Said "done" but Jira not Done
        if reported_status == "done" and jira_category != "Done":
            verification.mismatch_type = MismatchType.STATUS_DONE_NOT_DONE
            verification.mismatch_message = (
                f"Вы указали что завершили {verification.task_id}, "
                f"но в Jira статус: {verification.jira_status_name}"
            )
            return
        
        # 2. Said "starting" but Jira already Done
        if reported_status == "starting" and jira_category == "Done":
            verification.mismatch_type = MismatchType.STATUS_STARTED_ALREADY_DONE
            verification.mismatch_message = (
                f"Вы планируете начать {verification.task_id}, "
                f"но в Jira задача уже закрыта"
            )
            return
        
        # 3. Said "in_progress" but Jira still To Do
        if reported_status == "in_progress" and jira_category == "To Do":
            verification.mismatch_type = MismatchType.STATUS_STARTED_TODO
            verification.mismatch_message = (
                f"Вы работаете над {verification.task_id}, "
                f"но в Jira статус: To Do (не начата)"
            )
            return
        
        # 4. Task not in active sprint
        if not verification.in_active_sprint:
            verification.mismatch_type = MismatchType.OUT_OF_SPRINT
            verification.mismatch_message = (
                f"Задача {verification.task_id} не в активном спринте (Backlog)"
            )
            return
        
        # 5. Assignee mismatch (optional, only if we know user's Jira ID)
        if user_jira_account_id and verification.jira_assignee:
            if verification.jira_assignee != user_jira_account_id:
                verification.mismatch_type = MismatchType.ASSIGNEE_MISMATCH
                verification.mismatch_message = (
                    f"Задача {verification.task_id} назначена на другого человека"
                )
                return


__all__ = [
    "JiraStatusChecker",
    "StatusCheckResult", 
    "TaskVerification",
    "MismatchType",
]
