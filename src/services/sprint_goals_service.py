"""Service for managing sprint goals and tracking progress."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from src.services.jira_integration_service import JiraIntegrationService

logger = logging.getLogger("bot.sprint_goals")


@dataclass
class SprintGoal:
    """A single sprint goal with progress tracking."""
    title: str
    description: Optional[str] = None
    epic_key: Optional[str] = None  # Related Epic
    linked_issues: List[str] = field(default_factory=list)
    done_issues: int = 0
    total_issues: int = 0
    
    @property
    def progress_percent(self) -> int:
        if self.total_issues == 0:
            return 0
        return int((self.done_issues / self.total_issues) * 100)
    
    @property
    def status(self) -> str:
        """Goal status: completed, on_track, at_risk, blocked."""
        pct = self.progress_percent
        if pct >= 100:
            return "completed"
        elif pct >= 50:
            return "on_track"
        elif pct >= 25:
            return "at_risk"
        return "blocked"
    
    @property
    def status_emoji(self) -> str:
        status_map = {
            "completed": "✅",
            "on_track": "🟢",
            "at_risk": "🟡",
            "blocked": "🔴",
        }
        return status_map.get(self.status, "⚪")


@dataclass
class SprintGoalsOverview:
    """Overview of all sprint goals."""
    sprint_id: int
    sprint_name: str
    sprint_goal_text: Optional[str] = None  # Raw Sprint Goal from Jira
    goals: List[SprintGoal] = field(default_factory=list)
    day_number: int = 1
    total_days: int = 14
    
    @property
    def completed_goals(self) -> int:
        return sum(1 for g in self.goals if g.status == "completed")
    
    @property
    def at_risk_goals(self) -> int:
        return sum(1 for g in self.goals if g.status in ("at_risk", "blocked"))
    
    @property
    def overall_progress(self) -> int:
        if not self.goals:
            return 0
        return sum(g.progress_percent for g in self.goals) // len(self.goals)


class SprintGoalsService:
    """
    Manages sprint goals and tracks progress.
    
    Sprint goals can be:
    1. Explicitly set in Jira Sprint Goal field
    2. Derived from Epics in the sprint
    3. Manually defined via bot
    
    Features:
    - Parse Sprint Goal text from Jira
    - Link goals to Epics
    - Track progress per goal
    - Generate goal-based reports
    """
    
    def __init__(self, jira_service: "JiraIntegrationService"):
        self.jira_service = jira_service
    
    def get_sprint_goals(self, team_id: str) -> Optional[SprintGoalsOverview]:
        """
        Get sprint goals with progress.
        
        Args:
            team_id: Team key
            
        Returns:
            SprintGoalsOverview with goals and progress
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
            
            overview = SprintGoalsOverview(
                sprint_id=sprint.get("id"),
                sprint_name=sprint.get("name", "Sprint"),
                sprint_goal_text=sprint.get("goal"),
                day_number=day_number,
                total_days=total_days,
            )
            
            # Get sprint issues
            issues = client.get_sprint_issues(sprint.get("id"))
            
            # Group issues by Epic to derive goals
            epic_issues: Dict[str, Dict] = {}  # epic_key -> {name, issues, done}
            no_epic_issues = {"name": "Без эпика", "issues": [], "done": 0}
            
            for issue in issues:
                fields = issue.get("fields", {})
                issue_key = issue.get("key")
                status_cat = fields.get("status", {}).get("statusCategory", {}).get("key", "")
                is_done = status_cat == "done"
                
                # Find Epic
                epic_key = None
                epic_name = None
                
                parent = fields.get("parent")
                if parent:
                    parent_type = parent.get("fields", {}).get("issuetype", {}).get("name", "")
                    if parent_type == "Epic":
                        epic_key = parent.get("key")
                        epic_name = parent.get("fields", {}).get("summary", epic_key)
                
                if not epic_key:
                    epic_link = fields.get("epic") or fields.get("customfield_10014")
                    if epic_link:
                        if isinstance(epic_link, dict):
                            epic_key = epic_link.get("key")
                            epic_name = epic_link.get("name") or epic_link.get("fields", {}).get("summary", epic_key)
                        elif isinstance(epic_link, str):
                            epic_key = epic_link
                            epic_name = epic_link
                
                if epic_key:
                    if epic_key not in epic_issues:
                        epic_issues[epic_key] = {
                            "name": epic_name or epic_key,
                            "issues": [],
                            "done": 0,
                        }
                    epic_issues[epic_key]["issues"].append(issue_key)
                    if is_done:
                        epic_issues[epic_key]["done"] += 1
                else:
                    no_epic_issues["issues"].append(issue_key)
                    if is_done:
                        no_epic_issues["done"] += 1
            
            # Create goals from Epics
            for epic_key, data in epic_issues.items():
                goal = SprintGoal(
                    title=data["name"],
                    epic_key=epic_key,
                    linked_issues=data["issues"],
                    done_issues=data["done"],
                    total_issues=len(data["issues"]),
                )
                overview.goals.append(goal)
            
            # Add "Other tasks" goal if there are issues without Epic
            if no_epic_issues["issues"]:
                goal = SprintGoal(
                    title="Прочие задачи",
                    linked_issues=no_epic_issues["issues"],
                    done_issues=no_epic_issues["done"],
                    total_issues=len(no_epic_issues["issues"]),
                )
                overview.goals.append(goal)
            
            # Sort goals by progress (at-risk first)
            overview.goals.sort(
                key=lambda g: (g.status == "completed", g.progress_percent),
            )
            
            return overview
            
        except Exception as e:
            logger.error(f"Failed to get sprint goals: {e}")
            return None
    
    def parse_sprint_goal_text(self, goal_text: str) -> List[str]:
        """
        Parse Sprint Goal text into individual goals.
        
        Handles formats:
        - Bullet points (-, *, •)
        - Numbered lists (1., 2.)
        - Newline separated
        
        Args:
            goal_text: Raw Sprint Goal text
            
        Returns:
            List of individual goal strings
        """
        if not goal_text:
            return []
        
        goals = []
        
        # Split by newlines first
        lines = goal_text.strip().split("\n")
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            # Remove common list prefixes
            for prefix in ["-", "*", "•", "→"]:
                if line.startswith(prefix):
                    line = line[1:].strip()
                    break
            
            # Remove numbered prefixes like "1.", "2)"
            if len(line) > 2 and line[0].isdigit():
                if line[1] in ".)" or (len(line) > 2 and line[1].isdigit() and line[2] in ".)"):
                    idx = line.find(" ")
                    if idx > 0:
                        line = line[idx:].strip()
            
            if line and len(line) > 3:  # Skip very short lines
                goals.append(line)
        
        return goals
    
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
                
                day_number = max(1, min(day_number, total_days))
                
                return day_number, total_days
        except Exception:
            pass
        
        return 1, 14


__all__ = ["SprintGoalsService", "SprintGoal", "SprintGoalsOverview"]
