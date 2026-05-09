"""Service for calculating velocity and release forecasts."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from src.services.jira_integration_service import JiraIntegrationService

logger = logging.getLogger("bot.velocity")


@dataclass
class SprintStats:
    """Statistics for a single sprint."""
    sprint_id: int
    name: str
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    total_issues: int = 0
    done_issues: int = 0
    story_points_total: float = 0
    story_points_done: float = 0
    
    @property
    def completion_rate(self) -> float:
        if self.total_issues == 0:
            return 0.0
        return self.done_issues / self.total_issues
    
    @property
    def duration_days(self) -> int:
        if self.start_date and self.end_date:
            return (self.end_date - self.start_date).days + 1
        return 14  # Default 2 weeks


@dataclass
class VelocityData:
    """Velocity calculation results."""
    current_sprint: str
    current_done: int
    current_total: int
    current_points_done: float
    current_points_total: float
    
    # Historical data
    sprints_history: List[SprintStats] = field(default_factory=list)
    
    # Calculated metrics
    avg_velocity_issues: float = 0.0  # Issues per sprint
    avg_velocity_points: float = 0.0  # Story points per sprint
    trend: str = "stable"  # up, down, stable
    
    def to_dict(self) -> Dict:
        return {
            "current_sprint": self.current_sprint,
            "current_done": self.current_done,
            "current_total": self.current_total,
            "avg_velocity": self.avg_velocity_issues,
            "avg_velocity_points": self.avg_velocity_points,
            "trend": self.trend,
            "last_sprints": [
                (s.name, s.done_issues) for s in self.sprints_history[-5:]
            ],
        }


@dataclass
class ReleaseForecast:
    """Release forecast calculation."""
    release_name: str
    target_date: Optional[date] = None
    remaining_issues: int = 0
    remaining_points: float = 0
    
    # Forecast based on velocity
    sprints_needed: float = 0
    estimated_completion: Optional[date] = None
    confidence: str = "medium"  # high, medium, low
    risk_factors: List[str] = field(default_factory=list)
    
    @property
    def is_on_track(self) -> bool:
        if not self.target_date or not self.estimated_completion:
            return True
        return self.estimated_completion <= self.target_date


class VelocityService:
    """
    Calculates team velocity and release forecasts.
    
    Features:
    - Historical velocity from closed sprints
    - Current sprint progress
    - Release date forecasting
    - Trend analysis
    """
    
    def __init__(self, jira_service: "JiraIntegrationService"):
        self.jira_service = jira_service
    
    def get_velocity_data(self, team_id: str, sprints_back: int = 5) -> Optional[VelocityData]:
        """
        Calculate velocity from sprint history.
        
        Args:
            team_id: Team key
            sprints_back: Number of past sprints to analyze
            
        Returns:
            VelocityData with calculated metrics
        """
        config = self.jira_service.get_team_config(team_id)
        if not config or not config.board_id:
            return None
        
        client = self.jira_service.get_jira_client(team_id)
        if not client:
            return None
        
        try:
            # Get active sprint
            active_sprint = client.get_active_sprint(config.board_id)
            if not active_sprint:
                return None
            
            # Get current sprint stats
            current_issues = client.get_sprint_issues(active_sprint.get("id"))
            current_done = sum(
                1 for i in current_issues 
                if i.get("fields", {}).get("status", {}).get("statusCategory", {}).get("key") == "done"
            )
            
            velocity_data = VelocityData(
                current_sprint=active_sprint.get("name", "Sprint"),
                current_done=current_done,
                current_total=len(current_issues),
                current_points_done=0,
                current_points_total=0,
            )
            
            # Get closed sprints for history
            closed_sprints = client.get_closed_sprints(config.board_id, max_results=sprints_back)
            
            for sprint in closed_sprints:
                sprint_issues = client.get_sprint_issues(sprint.get("id"))
                done_count = sum(
                    1 for i in sprint_issues 
                    if i.get("fields", {}).get("status", {}).get("statusCategory", {}).get("key") == "done"
                )
                
                stats = SprintStats(
                    sprint_id=sprint.get("id"),
                    name=sprint.get("name", "Sprint"),
                    start_date=self._parse_date(sprint.get("startDate")),
                    end_date=self._parse_date(sprint.get("endDate")),
                    total_issues=len(sprint_issues),
                    done_issues=done_count,
                )
                velocity_data.sprints_history.append(stats)
            
            # Calculate average velocity
            if velocity_data.sprints_history:
                total_done = sum(s.done_issues for s in velocity_data.sprints_history)
                velocity_data.avg_velocity_issues = total_done / len(velocity_data.sprints_history)
                
                # Calculate trend
                velocity_data.trend = self._calculate_trend(velocity_data.sprints_history)
            
            return velocity_data
            
        except Exception as e:
            logger.error(f"Failed to calculate velocity: {e}")
            return None
    
    def forecast_release(
        self,
        team_id: str,
        release_name: str,
        target_date: Optional[date] = None,
        scope_jql: Optional[str] = None,
    ) -> Optional[ReleaseForecast]:
        """
        Calculate release forecast based on velocity.
        
        Args:
            team_id: Team key
            release_name: Name of the release
            target_date: Target release date
            scope_jql: JQL to get remaining scope (or use backlog)
            
        Returns:
            ReleaseForecast with estimated dates
        """
        velocity = self.get_velocity_data(team_id)
        if not velocity or velocity.avg_velocity_issues == 0:
            return None
        
        config = self.jira_service.get_team_config(team_id)
        if not config:
            return None
        
        client = self.jira_service.get_jira_client(team_id)
        if not client:
            return None
        
        try:
            # Get remaining scope
            # For now, use backlog issues count
            remaining = velocity.current_total - velocity.current_done
            
            # Calculate sprints needed
            sprints_needed = remaining / velocity.avg_velocity_issues if velocity.avg_velocity_issues > 0 else 0
            
            # Estimate completion date (assuming 2-week sprints)
            sprint_duration = 14
            if velocity.sprints_history:
                avg_duration = sum(s.duration_days for s in velocity.sprints_history) / len(velocity.sprints_history)
                sprint_duration = int(avg_duration)
            
            days_needed = int(sprints_needed * sprint_duration)
            estimated_completion = date.today() + timedelta(days=days_needed)
            
            # Determine confidence and risk factors
            risk_factors = []
            confidence = "medium"
            
            if velocity.trend == "down":
                risk_factors.append("Velocity снижается")
                confidence = "low"
            elif velocity.trend == "up":
                confidence = "high"
            
            if len(velocity.sprints_history) < 3:
                risk_factors.append("Мало данных для прогноза (< 3 спринтов)")
                confidence = "low"
            
            if target_date and estimated_completion > target_date:
                risk_factors.append(f"Прогноз позже дедлайна на {(estimated_completion - target_date).days} дней")
            
            return ReleaseForecast(
                release_name=release_name,
                target_date=target_date,
                remaining_issues=remaining,
                sprints_needed=sprints_needed,
                estimated_completion=estimated_completion,
                confidence=confidence,
                risk_factors=risk_factors,
            )
            
        except Exception as e:
            logger.error(f"Failed to forecast release: {e}")
            return None
    
    def _calculate_trend(self, sprints: List[SprintStats]) -> str:
        """Calculate velocity trend from sprint history."""
        if len(sprints) < 2:
            return "stable"
        
        # Compare recent vs older sprints
        recent = sprints[-2:]
        older = sprints[:-2] if len(sprints) > 2 else sprints[:1]
        
        recent_avg = sum(s.done_issues for s in recent) / len(recent)
        older_avg = sum(s.done_issues for s in older) / len(older) if older else recent_avg
        
        diff_pct = (recent_avg - older_avg) / older_avg if older_avg > 0 else 0
        
        if diff_pct > 0.1:
            return "up"
        elif diff_pct < -0.1:
            return "down"
        return "stable"
    
    def _parse_date(self, date_str: Optional[str]) -> Optional[date]:
        """Parse ISO date string."""
        if not date_str:
            return None
        try:
            return datetime.fromisoformat(date_str.replace("Z", "+00:00")).date()
        except Exception:
            return None


__all__ = ["VelocityService", "VelocityData", "ReleaseForecast", "SprintStats"]
