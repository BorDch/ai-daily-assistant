from __future__ import annotations

import base64
import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass
class JiraConfig:
    base_url: str
    user: str
    api_token: str
    project_key: str
    default_issue_type: str = "Task"
    verify_ssl: bool = True
    timeout: int = 20


class JiraClient:
    """
    Minimal Jira REST client (skeleton).
    Replace `_request` with production-grade HTTP (requests/httpx) if needed.
    """

    def __init__(self, config: JiraConfig):
        self.config = config

    def create_issue(self, payload: Dict) -> str:
        data = self._request("POST", "/rest/api/3/issue", payload)
        return data.get("key", "")

    def add_comment(self, issue_key: str, comment_body: Dict) -> None:
        self._request("POST", f"/rest/api/3/issue/{issue_key}/comment", {"body": comment_body})

    def transition_issue(self, issue_key: str, transition_id: str) -> None:
        self._request("POST", f"/rest/api/3/issue/{issue_key}/transitions", {"transition": {"id": transition_id}})

    def get_issue(self, issue_key: str, fields: Optional[List[str]] = None) -> Dict:
        """Get issue details."""
        query_params = []
        if fields:
            query_params.append(f"fields={','.join(fields)}")
        
        path = f"/rest/api/3/issue/{issue_key}"
        if query_params:
            path += "?" + "&".join(query_params)
            
        return self._request("GET", path)

    def search_issues(self, jql: str, fields: Optional[List[str]] = None, max_results: int = 50) -> List[Dict]:
        """Search issues using JQL.
        
        Uses the new /rest/api/3/search/jql endpoint (the old /rest/api/3/search was deprecated).
        See: https://developer.atlassian.com/changelog/#CHANGE-2046
        """
        payload = {
            "jql": jql,
            "maxResults": max_results,
            "fields": fields or ["summary", "status", "assignee"]
        }
        response = self._request("POST", "/rest/api/3/search/jql", payload)
        return response.get("issues", [])

    # ========================================================================
    # User Management (for Jira account linking)
    # ========================================================================
    def search_users(self, query: str, max_results: int = 10) -> List[Dict]:
        """Search users by email or display name.
        
        Returns list of users with accountId, displayName, emailAddress.
        """
        params = urllib.parse.urlencode({"query": query, "maxResults": max_results})
        return self._request("GET", f"/rest/api/3/user/search?{params}")

    def get_myself(self) -> Dict:
        """Get current user info - useful for validating API token."""
        return self._request("GET", "/rest/api/3/myself")

    def get_user_by_account_id(self, account_id: str) -> Dict:
        """Get user details by Atlassian accountId."""
        params = urllib.parse.urlencode({"accountId": account_id})
        return self._request("GET", f"/rest/api/3/user?{params}")

    # ========================================================================
    # Project & Board Management (for team setup)
    # ========================================================================
    def get_projects(self) -> List[Dict]:
        """Get list of accessible projects."""
        return self._request("GET", "/rest/api/3/project")

    def get_boards(self, project_key: Optional[str] = None) -> List[Dict]:
        """Get Scrum/Kanban boards, optionally filtered by project."""
        path = "/rest/agile/1.0/board"
        if project_key:
            path += f"?projectKeyOrId={project_key}"
        response = self._request("GET", path)
        return response.get("values", [])

    # ========================================================================
    # Sprint Management (for sprint analytics)
    # ========================================================================
    def get_active_sprint(self, board_id: int) -> Optional[Dict]:
        """Get the currently active sprint for a board."""
        response = self._request("GET", f"/rest/agile/1.0/board/{board_id}/sprint?state=active")
        sprints = response.get("values", [])
        return sprints[0] if sprints else None

    def get_sprint(self, sprint_id: int) -> Dict:
        """Get sprint details including goal."""
        return self._request("GET", f"/rest/agile/1.0/sprint/{sprint_id}")

    def get_sprint_issues(
        self, sprint_id: int, fields: Optional[List[str]] = None, max_results: int = 100
    ) -> List[Dict]:
        """Get all issues in a sprint."""
        default_fields = ["summary", "status", "assignee", "priority", "duedate", "issuelinks", "issuetype"]
        field_str = ",".join(fields or default_fields)
        response = self._request(
            "GET", f"/rest/agile/1.0/sprint/{sprint_id}/issue?fields={field_str}&maxResults={max_results}"
        )
        return response.get("issues", [])

    # ========================================================================
    # User-specific queries (for personal digest)
    # ========================================================================
    def get_user_issues(
        self, account_id: str, project_key: str, include_done: bool = False
    ) -> List[Dict]:
        """Get issues assigned to a specific user in a project."""
        status_filter = "" if include_done else " AND statusCategory != Done"
        jql = f'project = "{project_key}" AND assignee = "{account_id}"{status_filter}'
        return self.search_issues(jql)

    def get_user_sprint_issues(
        self, account_id: str, sprint_id: int, fields: Optional[List[str]] = None
    ) -> List[Dict]:
        """Get issues assigned to a user in a specific sprint."""
        all_issues = self.get_sprint_issues(sprint_id, fields)
        return [
            issue for issue in all_issues
            if issue.get("fields", {}).get("assignee", {}).get("accountId") == account_id
        ]

    def _request(self, method: str, path: str, payload: Optional[Dict] = None) -> Dict:
        url = f"{self.config.base_url.rstrip('/')}{path}"
        # Only send data for methods that need a body (POST, PUT, PATCH)
        data = None
        if method in ("POST", "PUT", "PATCH") and payload is not None:
            data = json.dumps(payload).encode("utf-8")
        elif method in ("POST", "PUT", "PATCH"):
            data = b"{}"
        
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Basic {self._basic_token()}",
        }
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=self.config.timeout) as response:
                raw = response.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"Jira HTTP error {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Jira network error: {exc}") from exc

    def _basic_token(self) -> str:
        raw = f"{self.config.user}:{self.config.api_token}".encode("utf-8")
        return base64.b64encode(raw).decode("utf-8")


__all__ = ["JiraClient", "JiraConfig"]
