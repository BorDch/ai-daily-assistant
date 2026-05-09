"""Service for Jira integration: team config management and user linking."""
from __future__ import annotations

import base64
import threading
from dataclasses import dataclass
from typing import Dict, List, Optional

from db.repositories import TeamJiraConfigRepository, TeamMemberRepository, TeamRepository
from db.session import session_scope
from src.integrations.jira.client import JiraClient, JiraConfig


@dataclass
class JiraTeamConfig:
    """Jira configuration for a team."""
    team_id: str
    base_url: str
    user_email: str
    project_key: str
    board_id: Optional[int] = None
    board_name: Optional[str] = None
    is_active: bool = True


@dataclass
class JiraUser:
    """Jira user info."""
    account_id: str
    display_name: str
    email: Optional[str] = None


class JiraIntegrationService:
    """Service for managing Jira integration per team."""

    def __init__(self, SessionLocal):
        self.SessionLocal = SessionLocal
        self.lock = threading.Lock()
        # Simple encryption key (in production, use proper key management)
        self._encryption_key = b"k2-jira-token-key-32bytes!!"[:32]

    # ========================================================================
    # Team Jira Config Management
    # ========================================================================
    def get_team_config(self, team_key: str) -> Optional[JiraTeamConfig]:
        """Get Jira configuration for a team."""
        with session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            jira_repo = TeamJiraConfigRepository(session)
            
            team = team_repo.get_by_key(team_key)
            if not team:
                return None
            
            cfg = jira_repo.get_by_team(team.id)
            if not cfg:
                return None
            
            return JiraTeamConfig(
                team_id=team_key,
                base_url=cfg.base_url,
                user_email=cfg.user_email,
                project_key=cfg.project_key,
                board_id=cfg.board_id,
                is_active=cfg.is_active,
            )

    def save_team_config(
        self,
        team_key: str,
        base_url: str,
        user_email: str,
        api_token: str,
        project_key: str,
        board_id: Optional[int] = None,
    ) -> bool:
        """Save Jira configuration for a team."""
        with self.lock, session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            jira_repo = TeamJiraConfigRepository(session)
            
            team = team_repo.get_by_key(team_key)
            if not team:
                return False
            
            # Encrypt token (simple base64 for now, use proper encryption in production)
            encrypted_token = self._encrypt_token(api_token)
            
            jira_repo.create_or_update(
                team_id=team.id,
                base_url=base_url.rstrip("/"),
                user_email=user_email,
                api_token_encrypted=encrypted_token,
                project_key=project_key,
                board_id=board_id if board_id and board_id > 0 else None,
            )
            return True

    def disconnect_team(self, team_key: str) -> bool:
        """Disconnect Jira from a team."""
        with self.lock, session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            jira_repo = TeamJiraConfigRepository(session)
            
            team = team_repo.get_by_key(team_key)
            if not team:
                return False
            
            return jira_repo.deactivate(team.id)

    def get_jira_client(self, team_key: str) -> Optional[JiraClient]:
        """Get a configured JiraClient for a team."""
        with session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            jira_repo = TeamJiraConfigRepository(session)
            
            team = team_repo.get_by_key(team_key)
            if not team:
                return None
            
            cfg = jira_repo.get_by_team(team.id)
            if not cfg or not cfg.is_active:
                return None
            
            # Decrypt token
            api_token = self._decrypt_token(cfg.api_token_encrypted)
            
            config = JiraConfig(
                base_url=cfg.base_url,
                user=cfg.user_email,
                api_token=api_token,
                project_key=cfg.project_key,
            )
            return JiraClient(config)

    # ========================================================================
    # User Jira Account Linking
    # ========================================================================
    def search_jira_users(self, team_key: str, query: str) -> List[JiraUser]:
        """Search for Jira users by email or name."""
        client = self.get_jira_client(team_key)
        if not client:
            return []
        
        try:
            users = client.search_users(query, max_results=5)
            return [
                JiraUser(
                    account_id=u.get("accountId", ""),
                    display_name=u.get("displayName", "Unknown"),
                    email=u.get("emailAddress"),
                )
                for u in users
                if u.get("accountId")
            ]
        except Exception:
            return []

    def get_jira_user(self, team_key: str, account_id: str) -> Optional[JiraUser]:
        """Get Jira user details by account ID."""
        client = self.get_jira_client(team_key)
        if not client:
            return None
        
        try:
            user = client.get_user_by_account_id(account_id)
            return JiraUser(
                account_id=user.get("accountId", account_id),
                display_name=user.get("displayName", "Unknown"),
                email=user.get("emailAddress"),
            )
        except Exception:
            return None

    def link_user_jira(self, team_key: str, user_id: str, account_id: str, display_name: str, email: str = None) -> bool:
        """Link a Telegram user to their Jira account."""
        with self.lock, session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            member_repo = TeamMemberRepository(session)
            
            team = team_repo.get_by_key(team_key)
            if not team:
                return False
            
            result = member_repo.set_jira_account(team.id, user_id, account_id, display_name, email)
            return result is not None

    def unlink_user_jira(self, team_key: str, user_id: str) -> bool:
        """Unlink a Telegram user from their Jira account."""
        with self.lock, session_scope(self.SessionLocal) as session:
            team_repo = TeamRepository(session)
            member_repo = TeamMemberRepository(session)
            
            team = team_repo.get_by_key(team_key)
            if not team:
                return False
            
            return member_repo.clear_jira_account(team.id, user_id)

    # ========================================================================
    # Jira API Helpers
    # ========================================================================
    def validate_credentials(self, base_url: str, email: str, api_token: str) -> bool:
        """Validate Jira credentials by calling /myself endpoint."""
        config = JiraConfig(
            base_url=base_url.rstrip("/"),
            user=email,
            api_token=api_token,
            project_key="",  # Not needed for validation
        )
        client = JiraClient(config)
        try:
            result = client.get_myself()
            return bool(result.get("accountId"))
        except Exception:
            return False

    def get_projects(self, team_key: str) -> List[Dict]:
        """Get list of Jira projects for a team."""
        client = self.get_jira_client(team_key)
        if not client:
            return []
        
        try:
            return client.get_projects()
        except Exception:
            return []

    def get_boards(self, team_key: str, project_key: Optional[str] = None) -> List[Dict]:
        """Get list of Jira boards for a team."""
        client = self.get_jira_client(team_key)
        if not client:
            return []
        
        try:
            return client.get_boards(project_key)
        except Exception:
            return []

    # ========================================================================
    # Sprint Analytics
    # ========================================================================
    def get_active_sprint_info(self, team_key: str) -> Optional[Dict]:
        """Get active sprint info with issue counts."""
        cfg = self.get_team_config(team_key)
        if not cfg or not cfg.board_id:
            return None
        
        client = self.get_jira_client(team_key)
        if not client:
            return None
        
        try:
            sprint = client.get_active_sprint(cfg.board_id)
            if not sprint:
                return None
            
            sprint_id = sprint.get("id")
            issues = client.get_sprint_issues(sprint_id) if sprint_id else []
            
            # Count by status category
            total = len(issues)
            done = 0
            in_progress = 0
            
            for issue in issues:
                status_cat = issue.get("fields", {}).get("status", {}).get("statusCategory", {}).get("key", "")
                if status_cat == "done":
                    done += 1
                elif status_cat == "indeterminate":
                    in_progress += 1
            
            return {
                "id": sprint_id,
                "name": sprint.get("name", "Sprint"),
                "goal": sprint.get("goal"),
                "start_date": sprint.get("startDate", "")[:10] if sprint.get("startDate") else None,
                "end_date": sprint.get("endDate", "")[:10] if sprint.get("endDate") else None,
                "total_issues": total,
                "done_issues": done,
                "in_progress_issues": in_progress,
            }
        except Exception:
            return None

    def get_sprint_tasks(self, team_key: str, user_id: str = None) -> List[Dict]:
        """Get tasks in active sprint formatted for display.
        
        Args:
            team_key: Team identifier
            user_id: Telegram user ID. If provided, filters tasks by user's Jira account.
                    If user is teamlead, returns all tasks. Otherwise returns only user's tasks.
        
        Returns:
            List of task dicts with keys: key, summary, status, assignee, priority, assignee_account_id
        """
        cfg = self.get_team_config(team_key)
        if not cfg or not cfg.board_id:
            return []
        
        client = self.get_jira_client(team_key)
        if not client:
            return []
        
        try:
            sprint = client.get_active_sprint(cfg.board_id)
            if not sprint:
                return []
            
            issues = client.get_sprint_issues(sprint.get("id"))
            
            # Check if user is teamlead or regular member
            user_jira_account_id = None
            is_teamlead = False
            
            if user_id:
                from db.repositories import TeamRepository, TeamMemberRepository
                from db.session import session_scope
                
                with session_scope(self.SessionLocal) as session:
                    team_repo = TeamRepository(session)
                    member_repo = TeamMemberRepository(session)
                    
                    team = team_repo.get_by_key(team_key)
                    if team:
                        member = member_repo.get_member(team.id, user_id)
                        if member:
                            is_teamlead = member.role == "teamlead"
                            user_jira_account_id = member.jira_account_id
            
            tasks = []
            for issue in issues:
                fields = issue.get("fields", {})
                assignee = fields.get("assignee", {})
                assignee_account_id = assignee.get("accountId", "") if assignee else ""
                status = fields.get("status", {})
                
                # Filter: regular members see only their tasks
                if user_id and not is_teamlead:
                    if not user_jira_account_id or assignee_account_id != user_jira_account_id:
                        continue
                
                tasks.append({
                    "key": issue.get("key", ""),
                    "summary": fields.get("summary", ""),
                    "status": status.get("name", "Unknown"),
                    "assignee": assignee.get("displayName", "") if assignee else "",
                    "assignee_account_id": assignee_account_id,
                    "priority": fields.get("priority", {}).get("name", ""),
                })
            
            return tasks
        except Exception:
            return []

    def get_sprint_tasks_by_member(self, team_key: str) -> Dict[str, List[Dict]]:
        """Get all sprint tasks grouped by team member (for teamlead view).
        
        Returns:
            Dict mapping member display name to list of their tasks.
            Includes 'Unassigned' key for tasks without assignee.
        """
        cfg = self.get_team_config(team_key)
        if not cfg or not cfg.board_id:
            return {}
        
        client = self.get_jira_client(team_key)
        if not client:
            return {}
        
        try:
            sprint = client.get_active_sprint(cfg.board_id)
            if not sprint:
                return {}
            
            issues = client.get_sprint_issues(sprint.get("id"))
            
            # Get team members with Jira accounts
            from db.repositories import TeamRepository, TeamMemberRepository
            from db.session import session_scope
            
            member_map = {}  # jira_account_id -> display_name
            
            with session_scope(self.SessionLocal) as session:
                team_repo = TeamRepository(session)
                member_repo = TeamMemberRepository(session)
                
                team = team_repo.get_by_key(team_key)
                if team:
                    members = member_repo.list_members(team.id)
                    for member in members:
                        if member.jira_account_id:
                            # Prefer bot display name, fallback to Jira name
                            display = member.display_name or member.jira_display_name or member.tg_first_name or member.user_id
                            member_map[member.jira_account_id] = display
            
            # Group tasks by assignee
            tasks_by_member = {}
            
            for issue in issues:
                fields = issue.get("fields", {})
                assignee = fields.get("assignee", {})
                assignee_account_id = assignee.get("accountId", "") if assignee else ""
                status = fields.get("status", {})
                
                # Determine member name
                if assignee_account_id and assignee_account_id in member_map:
                    member_name = member_map[assignee_account_id]
                elif assignee:
                    member_name = assignee.get("displayName", "Unknown")
                else:
                    member_name = "Unassigned"
                
                task = {
                    "key": issue.get("key", ""),
                    "summary": fields.get("summary", ""),
                    "status": status.get("name", "Unknown"),
                    "priority": fields.get("priority", {}).get("name", ""),
                }
                
                if member_name not in tasks_by_member:
                    tasks_by_member[member_name] = []
                tasks_by_member[member_name].append(task)
            
            return tasks_by_member
        except Exception:
            return {}

    def get_velocity_data(self, team_key: str) -> Optional[Dict]:
        """Get velocity data for the team."""
        cfg = self.get_team_config(team_key)
        if not cfg or not cfg.board_id:
            return None
        
        client = self.get_jira_client(team_key)
        if not client:
            return None
        
        try:
            # Get current sprint
            sprint = client.get_active_sprint(cfg.board_id)
            if not sprint:
                return None
            
            sprint_id = sprint.get("id")
            issues = client.get_sprint_issues(sprint_id) if sprint_id else []
            
            # Count done issues
            done = sum(
                1 for i in issues 
                if i.get("fields", {}).get("status", {}).get("statusCategory", {}).get("key") == "done"
            )
            
            # For now, return simple data (could be enhanced with historical data)
            return {
                "current_sprint": sprint.get("name", "Sprint"),
                "current_done": done,
                "current_total": len(issues),
                "avg_velocity": float(done),  # Would need historical data for real average
                "history": [],  # Would need to fetch closed sprints
            }
        except Exception:
            return None

    def get_issue_status(self, team_key: str, issue_key: str) -> Optional[str]:
        """Get status of a specific issue."""
        client = self.get_jira_client(team_key)
        if not client:
            return None
        
        try:
            issue = client.get_issue(issue_key, fields=["status"])
            return issue.get("fields", {}).get("status", {}).get("name")
        except Exception:
            return None

    def verify_task_statuses(self, team_key: str, task_ids: List[str]) -> List[tuple]:
        """Verify task statuses in Jira and return mismatches.
        
        Returns: List of (task_id, reported_status, jira_status)
        """
        mismatches = []
        client = self.get_jira_client(team_key)
        if not client:
            return mismatches
        
        for task_id in task_ids:
            try:
                issue = client.get_issue(task_id, fields=["status"])
                jira_status = issue.get("fields", {}).get("status", {}).get("name", "Unknown")
                # For now, just return the Jira status - actual mismatch detection
                # would need to compare with what user reported
                mismatches.append((task_id, "reported", jira_status))
            except Exception:
                continue
        
        return mismatches

    # ========================================================================
    # Token Encryption (simple implementation)
    # ========================================================================
    def _encrypt_token(self, token: str) -> str:
        """Simple token encryption (base64 + XOR with key)."""
        # In production, use proper encryption (Fernet, AES, etc.)
        key_bytes = self._encryption_key
        token_bytes = token.encode("utf-8")
        
        # XOR with repeating key
        encrypted = bytes(
            b ^ key_bytes[i % len(key_bytes)]
            for i, b in enumerate(token_bytes)
        )
        return base64.b64encode(encrypted).decode("utf-8")

    def _decrypt_token(self, encrypted: str) -> str:
        """Decrypt token."""
        key_bytes = self._encryption_key
        encrypted_bytes = base64.b64decode(encrypted.encode("utf-8"))
        
        # XOR with repeating key (same operation decrypts)
        decrypted = bytes(
            b ^ key_bytes[i % len(key_bytes)]
            for i, b in enumerate(encrypted_bytes)
        )
        return decrypted.decode("utf-8")


__all__ = ["JiraIntegrationService", "JiraTeamConfig", "JiraUser"]
