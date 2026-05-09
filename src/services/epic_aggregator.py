"""Service for aggregating sprint issues by Epic for PO analytics."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from src.services.jira_integration_service import JiraIntegrationService

logger = logging.getLogger("bot.epic_aggregator")


@dataclass
class EpicProgress:
    """Progress information for a single Epic."""
    epic_key: str
    epic_name: str
    done_count: int = 0
    wip_count: int = 0
    todo_count: int = 0
    blockers: List[str] = field(default_factory=list)  # List of blocker issue keys
    
    @property
    def total(self) -> int:
        return self.done_count + self.wip_count + self.todo_count
    
    @property
    def progress_percent(self) -> int:
        if self.total == 0:
            return 0
        return int((self.done_count / self.total) * 100)
    
    @property
    def risk_level(self) -> str:
        """Determine risk level: ok, warning, critical."""
        if self.blockers:
            return "critical"
        if self.progress_percent < 30 and self.total > 3:
            return "warning"
        if self.todo_count > self.done_count * 2:
            return "warning"
        return "ok"
    
    @property
    def status_emoji(self) -> str:
        if self.progress_percent >= 80:
            return "✅"
        elif self.risk_level == "critical":
            return "❌"
        elif self.risk_level == "warning":
            return "⚠️"
        elif self.progress_percent >= 50:
            return "🟡"
        else:
            return "🔴"


@dataclass
class SprintOverview:
    """Overview of sprint progress grouped by Epic."""
    sprint_id: int
    sprint_name: str
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    day_number: int = 1
    total_days: int = 14
    
    # Aggregated stats
    total_issues: int = 0
    done_issues: int = 0
    wip_issues: int = 0
    todo_issues: int = 0
    
    # Epics
    epics: List[EpicProgress] = field(default_factory=list)
    
    # Issues without Epic
    no_epic_done: int = 0
    no_epic_wip: int = 0
    no_epic_todo: int = 0
    
    @property
    def progress_percent(self) -> int:
        if self.total_issues == 0:
            return 0
        return int((self.done_issues / self.total_issues) * 100)
    
    @property
    def expected_progress(self) -> int:
        """Expected progress based on day of sprint."""
        if self.total_days == 0:
            return 0
        return int((self.day_number / self.total_days) * 100)
    
    @property
    def is_behind_schedule(self) -> bool:
        return self.progress_percent < self.expected_progress - 10
    
    @property
    def at_risk_epics(self) -> List[EpicProgress]:
        return [e for e in self.epics if e.risk_level in ("warning", "critical")]


class EpicAggregator:
    """
    Aggregates sprint issues by Epic for PO analytics.
    
    Provides:
    - Progress per Epic (Done/WIP/ToDo)
    - Overall sprint progress
    - Risk assessment per Epic
    """
    
    def __init__(self, jira_service: "JiraIntegrationService"):
        self.jira_service = jira_service
    
    def get_sprint_overview(self, team_id: str) -> Optional[SprintOverview]:
        """
        Get sprint overview with issues grouped by Epic.
        
        Args:
            team_id: Team key
            
        Returns:
            SprintOverview with all data or None if no active sprint
        """
        config = self.jira_service.get_team_config(team_id)
        if not config or not config.board_id:
            return None
        
        client = self.jira_service.get_jira_client(team_id)
        if not client:
            return None
        
        try:
            # Get active sprint
            sprint = client.get_active_sprint(config.board_id)
            if not sprint:
                return None
            
            # Calculate sprint days
            day_number, total_days = self._calculate_sprint_days(sprint)
            
            overview = SprintOverview(
                sprint_id=sprint.get("id"),
                sprint_name=sprint.get("name", "Sprint"),
                start_date=sprint.get("startDate", "")[:10] if sprint.get("startDate") else None,
                end_date=sprint.get("endDate", "")[:10] if sprint.get("endDate") else None,
                day_number=day_number,
                total_days=total_days,
            )
            
            # Get sprint issues with Epic info
            issues = client.get_sprint_issues(sprint.get("id"))
            
            # Group by Epic
            epic_map: Dict[str, EpicProgress] = {}
            
            for issue in issues:
                fields = issue.get("fields", {})
                status_cat = fields.get("status", {}).get("statusCategory", {}).get("key", "")
                
                # Get Epic info
                epic_key = None
                epic_name = "Без эпика"
                
                # Try to get Epic from parent (for subtasks)
                parent = fields.get("parent")
                if parent:
                    parent_type = parent.get("fields", {}).get("issuetype", {}).get("name", "")
                    if parent_type == "Epic":
                        epic_key = parent.get("key")
                        epic_name = parent.get("fields", {}).get("summary", epic_key)
                
                # Try to get Epic from epic link field (varies by Jira setup)
                if not epic_key:
                    epic_link = fields.get("epic") or fields.get("customfield_10014")
                    if epic_link:
                        if isinstance(epic_link, dict):
                            epic_key = epic_link.get("key")
                            epic_name = epic_link.get("name") or epic_link.get("fields", {}).get("summary", epic_key)
                        elif isinstance(epic_link, str):
                            epic_key = epic_link
                            epic_name = epic_link
                
                # Update totals
                overview.total_issues += 1
                
                # Get or create Epic progress
                if epic_key:
                    if epic_key not in epic_map:
                        epic_map[epic_key] = EpicProgress(
                            epic_key=epic_key,
                            epic_name=epic_name,
                        )
                    epic_progress = epic_map[epic_key]
                else:
                    epic_progress = None
                
                # Count by status
                if status_cat == "done":
                    overview.done_issues += 1
                    if epic_progress:
                        epic_progress.done_count += 1
                    else:
                        overview.no_epic_done += 1
                elif status_cat == "indeterminate":
                    overview.wip_issues += 1
                    if epic_progress:
                        epic_progress.wip_count += 1
                    else:
                        overview.no_epic_wip += 1
                else:
                    overview.todo_issues += 1
                    if epic_progress:
                        epic_progress.todo_count += 1
                    else:
                        overview.no_epic_todo += 1
                
                # Check for blockers
                priority = fields.get("priority", {}).get("name", "").lower()
                if priority in ("blocker", "highest", "critical"):
                    if epic_progress:
                        epic_progress.blockers.append(issue.get("key"))
            
            # Sort epics by progress (lowest first = most attention needed)
            overview.epics = sorted(
                epic_map.values(),
                key=lambda e: (e.risk_level != "critical", e.risk_level != "warning", e.progress_percent),
            )
            
            return overview
            
        except Exception as e:
            logger.error(f"Failed to get sprint overview: {e}")
            return None
    
    def get_epic_details(self, team_id: str, epic_key: str) -> Optional[Dict]:
        """
        Get detailed information about a specific Epic.
        
        Args:
            team_id: Team key
            epic_key: Epic issue key
            
        Returns:
            Dict with Epic details and issues
        """
        client = self.jira_service.get_jira_client(team_id)
        if not client:
            return None
        
        try:
            # Get Epic issue
            epic = client.get_issue(epic_key, fields=["summary", "status", "description"])
            if not epic:
                return None
            
            # Get issues in Epic (via JQL)
            # This requires JQL search capability
            config = self.jira_service.get_team_config(team_id)
            if not config or not config.board_id:
                return None
            
            sprint = client.get_active_sprint(config.board_id)
            if not sprint:
                return None
            
            # Get all sprint issues and filter by Epic
            issues = client.get_sprint_issues(sprint.get("id"))
            epic_issues = {
                "done": [],
                "wip": [],
                "todo": [],
            }
            
            for issue in issues:
                fields = issue.get("fields", {})
                
                # Check if issue belongs to this Epic
                parent = fields.get("parent")
                epic_link = fields.get("epic") or fields.get("customfield_10014")
                
                belongs_to_epic = False
                if parent and parent.get("key") == epic_key:
                    belongs_to_epic = True
                elif isinstance(epic_link, dict) and epic_link.get("key") == epic_key:
                    belongs_to_epic = True
                elif isinstance(epic_link, str) and epic_link == epic_key:
                    belongs_to_epic = True
                
                if not belongs_to_epic:
                    continue
                
                status_cat = fields.get("status", {}).get("statusCategory", {}).get("key", "")
                issue_info = {
                    "key": issue.get("key"),
                    "summary": fields.get("summary", ""),
                    "status": fields.get("status", {}).get("name", ""),
                    "assignee": fields.get("assignee", {}).get("displayName", "") if fields.get("assignee") else "",
                }
                
                if status_cat == "done":
                    epic_issues["done"].append(issue_info)
                elif status_cat == "indeterminate":
                    epic_issues["wip"].append(issue_info)
                else:
                    epic_issues["todo"].append(issue_info)
            
            return {
                "key": epic_key,
                "name": epic.get("fields", {}).get("summary", epic_key),
                "status": epic.get("fields", {}).get("status", {}).get("name", ""),
                "issues": epic_issues,
                "done_count": len(epic_issues["done"]),
                "wip_count": len(epic_issues["wip"]),
                "todo_count": len(epic_issues["todo"]),
            }
            
        except Exception as e:
            logger.error(f"Failed to get Epic details: {e}")
            return None
    
    def _calculate_sprint_days(self, sprint: Dict) -> tuple[int, int]:
        """Calculate current day and total days of sprint."""
        from datetime import datetime, date
        
        start_str = sprint.get("startDate", "")
        end_str = sprint.get("endDate", "")
        
        try:
            if start_str and end_str:
                start = datetime.fromisoformat(start_str.replace("Z", "+00:00")).date()
                end = datetime.fromisoformat(end_str.replace("Z", "+00:00")).date()
                today = date.today()
                
                total_days = (end - start).days + 1
                day_number = (today - start).days + 1
                
                # Clamp values
                day_number = max(1, min(day_number, total_days))
                
                return day_number, total_days
        except Exception:
            pass
        
        return 1, 14  # Default 2-week sprint


__all__ = ["EpicAggregator", "EpicProgress", "SprintOverview"]
