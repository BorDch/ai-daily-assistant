"""Tests for Jira lookup service.

Tests all scenarios:
1. Direct key match (NEUR-5 exists) -> MATCHED
2. Key not found, but found by summary search (BOT-5 -> NEUR-5) -> MATCHED  
3. Key not found, summary search empty, different project prefix -> WRONG_PROJECT
4. Key not found, summary search empty, same project prefix -> NOT_FOUND
5. No explicit key in text -> AMBIGUOUS
6. Jira not configured for team -> NOT_FOUND
7. 403 Forbidden error -> FORBIDDEN
"""
import pytest
from unittest.mock import Mock, MagicMock, patch
from typing import Optional

from src.application.daily.jira_lookup import JiraLookupService
from src.application.daily.models import (
    JiraLookupStatus,
    JiraLookupResult,
    JiraIssueInfo,
    DailyItem,
    TaskIntent,
)


class MockJiraClient:
    """Mock Jira client for testing."""
    
    def __init__(self):
        self.issues = {}  # key -> issue_data
        self.search_results = {}  # search_text -> [issues]
        self.raise_on_get = {}  # key -> exception
    
    def add_issue(self, key: str, summary: str, status: str = "In Progress"):
        """Add a mock issue."""
        self.issues[key] = {
            "key": key,
            "fields": {
                "summary": summary,
                "status": {"name": status, "statusCategory": {"key": "indeterminate"}},
                "assignee": {"accountId": "user123", "displayName": "Test User"},
                "duedate": None,
                "priority": {"name": "Medium"},
            }
        }
    
    def add_search_result(self, search_text: str, issues: list):
        """Add mock search results for a query."""
        self.search_results[search_text] = issues
    
    def set_raise_on_get(self, key: str, error_code: int):
        """Set an exception to raise when getting a specific issue."""
        self.raise_on_get[key] = RuntimeError(f"Jira HTTP error {error_code}: Not found")
    
    def get_issue(self, issue_key: str, fields: Optional[list] = None):
        """Mock get_issue."""
        if issue_key in self.raise_on_get:
            raise self.raise_on_get[issue_key]
        if issue_key in self.issues:
            return self.issues[issue_key]
        raise RuntimeError(f"Jira HTTP error 404: Issue {issue_key} not found")
    
    def search_issues(self, jql: str, fields: Optional[list] = None, max_results: int = 50):
        """Mock search_issues."""
        # Extract search text from JQL like: summary ~ "BOT-5"
        for search_text, results in self.search_results.items():
            if search_text in jql:
                return results
        return []


class MockJiraIntegrationService:
    """Mock JiraIntegrationService for testing."""
    
    def __init__(self, client: MockJiraClient = None, project_key: str = "NEUR"):
        self.client = client or MockJiraClient()
        self.project_key = project_key
    
    def get_jira_client(self, team_key: str):
        """Return mock client."""
        return self.client
    
    def get_team_config(self, team_key: str):
        """Return mock config."""
        config = Mock()
        config.project_key = self.project_key
        return config
    
    def get_active_sprint_info(self, team_key: str):
        """Return mock sprint info."""
        return {"id": 1, "name": "Sprint 1"}
    
    def get_sprint_tasks(self, team_key: str):
        """Return mock sprint tasks."""
        return []


class TestJiraLookupService:
    """Tests for JiraLookupService."""
    
    def test_direct_key_match_found(self):
        """Test: Direct key match - issue exists in Jira."""
        # Setup
        client = MockJiraClient()
        client.add_issue("NEUR-5", "BOT-5 Инвайт-ссылки: создать/обновить/отозвать")
        
        service = MockJiraIntegrationService(client, project_key="NEUR")
        # Disable sprint check by returning None
        service.get_active_sprint_info = lambda team_key: None
        lookup = JiraLookupService(service)
        
        item = DailyItem(
            raw_text="закончил NEUR-5",
            section="yesterday",
            explicit_key="NEUR-5",
            intent=TaskIntent.COMPLETED,
        )
        
        # Act
        result = lookup.lookup_item("team1", item, project_key="NEUR")
        
        # Assert
        # Issue found, but may be OUT_OF_SPRINT if sprint check is enabled
        assert result.status in [JiraLookupStatus.MATCHED, JiraLookupStatus.OUT_OF_SPRINT]
        assert result.issue is not None
        assert result.issue.key == "NEUR-5"
        assert "BOT-5" in result.issue.summary
    
    def test_key_not_found_but_found_by_summary(self):
        """Test: Key BOT-5 not found, but NEUR-5 found by summary search."""
        # Setup
        client = MockJiraClient()
        # BOT-5 doesn't exist as a key
        client.set_raise_on_get("BOT-5", 404)
        # But NEUR-5 has "BOT-5" in summary
        client.add_issue("NEUR-5", "BOT-5 Инвайт-ссылки: создать/обновить/отозвать")
        # Search for "BOT-5" returns NEUR-5
        client.add_search_result("BOT-5", [client.issues["NEUR-5"]])
        
        service = MockJiraIntegrationService(client, project_key="NEUR")
        lookup = JiraLookupService(service)
        
        item = DailyItem(
            raw_text="закончил BOT-5 Инвайт-ссылки",
            section="yesterday",
            explicit_key="BOT-5",
            intent=TaskIntent.COMPLETED,
        )
        
        # Act
        result = lookup.lookup_item("team1", item, project_key="NEUR")
        
        # Assert
        assert result.status == JiraLookupStatus.MATCHED, f"Expected MATCHED, got {result.status}: {result.reason}"
        assert result.issue is not None
        assert result.issue.key == "NEUR-5"
        # Item's explicit_key should be updated
        assert item.explicit_key == "NEUR-5"
    
    def test_key_not_found_different_project_prefix(self):
        """Test: Key BOT-5 not found, no summary match, different project -> WRONG_PROJECT."""
        # Setup
        client = MockJiraClient()
        client.set_raise_on_get("BOT-5", 404)
        # No search results
        
        service = MockJiraIntegrationService(client, project_key="NEUR")
        lookup = JiraLookupService(service)
        
        item = DailyItem(
            raw_text="закончил BOT-5",
            section="yesterday",
            explicit_key="BOT-5",
            intent=TaskIntent.COMPLETED,
        )
        
        # Act
        result = lookup.lookup_item("team1", item, project_key="NEUR")
        
        # Assert
        assert result.status == JiraLookupStatus.WRONG_PROJECT
        assert "BOT" in result.reason or "NEUR" in result.reason
        assert len(result.risks) > 0
    
    def test_key_not_found_same_project_prefix(self):
        """Test: Key NEUR-999 not found, same project prefix -> NOT_FOUND."""
        # Setup
        client = MockJiraClient()
        client.set_raise_on_get("NEUR-999", 404)
        # No search results
        
        service = MockJiraIntegrationService(client, project_key="NEUR")
        lookup = JiraLookupService(service)
        
        item = DailyItem(
            raw_text="закончил NEUR-999",
            section="yesterday",
            explicit_key="NEUR-999",
            intent=TaskIntent.COMPLETED,
        )
        
        # Act
        result = lookup.lookup_item("team1", item, project_key="NEUR")
        
        # Assert
        assert result.status == JiraLookupStatus.NOT_FOUND
        assert "NEUR-999" in result.reason
    
    def test_no_explicit_key_ambiguous(self):
        """Test: No Jira key in text -> AMBIGUOUS."""
        # Setup
        client = MockJiraClient()
        service = MockJiraIntegrationService(client, project_key="NEUR")
        lookup = JiraLookupService(service)
        
        item = DailyItem(
            raw_text="делал кнопку времени",
            section="yesterday",
            explicit_key=None,
            intent=TaskIntent.COMPLETED,
        )
        
        # Act
        result = lookup.lookup_item("team1", item, project_key="NEUR")
        
        # Assert
        assert result.status == JiraLookupStatus.AMBIGUOUS
    
    def test_jira_not_configured(self):
        """Test: Jira not configured for team -> NOT_FOUND."""
        # Setup
        service = Mock()
        service.get_jira_client.return_value = None
        service.get_team_config.return_value = None
        
        lookup = JiraLookupService(service)
        
        item = DailyItem(
            raw_text="закончил NEUR-5",
            section="yesterday",
            explicit_key="NEUR-5",
            intent=TaskIntent.COMPLETED,
        )
        
        # Act
        result = lookup.lookup_item("team1", item, project_key="NEUR")
        
        # Assert
        assert result.status == JiraLookupStatus.NOT_FOUND
        assert "не подключена" in result.reason
    
    def test_forbidden_error(self):
        """Test: 403 Forbidden error -> FORBIDDEN."""
        # Setup
        client = MockJiraClient()
        client.set_raise_on_get("NEUR-5", 403)
        
        service = MockJiraIntegrationService(client, project_key="NEUR")
        lookup = JiraLookupService(service)
        
        item = DailyItem(
            raw_text="закончил NEUR-5",
            section="yesterday",
            explicit_key="NEUR-5",
            intent=TaskIntent.COMPLETED,
        )
        
        # Act
        result = lookup.lookup_item("team1", item, project_key="NEUR")
        
        # Assert
        assert result.status == JiraLookupStatus.FORBIDDEN
        assert "доступа" in result.reason.lower()
    
    def test_multiple_items_lookup(self):
        """Test: lookup_items processes multiple items."""
        # Setup
        client = MockJiraClient()
        client.add_issue("NEUR-1", "Task 1")
        client.add_issue("NEUR-2", "Task 2")
        client.set_raise_on_get("BOT-3", 404)
        
        service = MockJiraIntegrationService(client, project_key="NEUR")
        # Disable sprint check
        service.get_active_sprint_info = lambda team_key: None
        lookup = JiraLookupService(service)
        
        items = [
            DailyItem(raw_text="NEUR-1", section="yesterday", explicit_key="NEUR-1", intent=TaskIntent.COMPLETED),
            DailyItem(raw_text="NEUR-2", section="today", explicit_key="NEUR-2", intent=TaskIntent.WILL_START),
            DailyItem(raw_text="BOT-3", section="today", explicit_key="BOT-3", intent=TaskIntent.WILL_START),
        ]
        
        # Act
        results = lookup.lookup_items("team1", items)
        
        # Assert
        assert len(results) == 3
        # First two found (may be OUT_OF_SPRINT without sprint data)
        assert results[0][1].status in [JiraLookupStatus.MATCHED, JiraLookupStatus.OUT_OF_SPRINT]
        assert results[1][1].status in [JiraLookupStatus.MATCHED, JiraLookupStatus.OUT_OF_SPRINT]
        # Third not found, different project prefix
        assert results[2][1].status == JiraLookupStatus.WRONG_PROJECT


class TestJiraClientSearchMigration:
    """Test that Jira client uses the new search endpoint."""
    
    def test_search_uses_new_endpoint(self):
        """Verify search_issues uses /rest/api/3/search/jql endpoint."""
        from src.integrations.jira.client import JiraClient, JiraConfig
        
        config = JiraConfig(
            base_url="https://test.atlassian.net",
            user="test@test.com",
            api_token="test-token",
            project_key="TEST",
        )
        client = JiraClient(config)
        
        # Mock the _request method
        client._request = Mock(return_value={"issues": []})
        
        # Call search_issues
        client.search_issues("project = TEST")
        
        # Verify the correct endpoint was called
        client._request.assert_called_once()
        call_args = client._request.call_args
        assert call_args[0][0] == "POST"
        assert call_args[0][1] == "/rest/api/3/search/jql"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
