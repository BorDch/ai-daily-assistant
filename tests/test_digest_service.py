"""Tests for DigestService."""
import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, Mock

from src.services.digest_service import DigestService, TeamDigest, PersonalDigest
from src.services.schedule_service import TeamMember
from src.domain.models import ParseResult, Task, Blocker

class MockDailyReport:
    def __init__(self, user_id, team_id, created_at, parsed_json=None):
        self.user_id = user_id
        self.team_id = team_id
        self.created_at = created_at
        self.parsed_json = parsed_json

class TestDigestService:
    @pytest.fixture
    def mock_session(self):
        return MagicMock()

    @pytest.fixture
    def service(self, mock_session):
        return DigestService(lambda: mock_session)

    def test_generate_team_digest_handles_string_dates(self, service, mock_session):
        """Test that digest generation handles string dates in member.last_report_at."""
        # Setup
        now = datetime.now(timezone.utc)
        yesterday_str = (now - timedelta(days=1)).isoformat()
        
        members = [
            TeamMember(user_id="user1", role="dev", should_report=True, last_report_at=yesterday_str),
            TeamMember(user_id="user2", role="qa", should_report=True, last_report_at=None)
        ]
        
        # Mock repository
        mock_repo = MagicMock()
        mock_repo.list_recent.return_value = []
        
        # Mock session context manager
        mock_session.__enter__.return_value = mock_session
        # Inject mock repo - this is a bit tricky with the current design where repo is instantiated inside method
        # We'll mock the repository class import in the service module or just mock the session.execute
        # Since DigestService instantiates DailyReportRepository(session), we can mock that class if we patch it.
        # But simpler is to rely on duck typing if possible, or patch.
        
        with pytest.MonkeyPatch.context() as m:
            mock_repo_cls = MagicMock()
            mock_repo_instance = MagicMock()
            mock_repo_cls.return_value = mock_repo_instance
            mock_repo_instance.list_recent.return_value = []
            
            m.setattr("src.services.digest_service.DailyReportRepository", mock_repo_cls)
            
            digest = service.generate_team_digest("team1", "Team 1", members)
            
            assert digest.team_id == "team1"
            assert len(digest.members) == 2
            
            # user1 reported yesterday (string date handled correctly)
            # Whether user1 is overdue depends on exact microseconds, but we mainly test that it didn't crash on string subtraction
            # user2 never reported, so should be overdue
            assert digest.members[1].is_overdue is True

    def test_generate_team_digest_overdue_logic(self, service, mock_session):
        now = datetime.now(timezone.utc)
        # 25 hours ago
        long_ago_str = (now - timedelta(hours=25)).isoformat()
        # 5 hours ago
        recent_str = (now - timedelta(hours=5)).isoformat()
        
        members = [
            TeamMember(user_id="user_overdue", role="dev", should_report=True, last_report_at=long_ago_str),
            TeamMember(user_id="user_ok", role="dev", should_report=True, last_report_at=recent_str)
        ]
        
        with pytest.MonkeyPatch.context() as m:
            mock_repo_cls = MagicMock()
            mock_repo_instance = MagicMock()
            mock_repo_cls.return_value = mock_repo_instance
            mock_repo_instance.list_recent.return_value = []
            m.setattr("src.services.digest_service.DailyReportRepository", mock_repo_cls)
            
            digest = service.generate_team_digest("team1", "Team 1", members)
            
            overdue_member = next(m for m in digest.members if m.user_id == "user_overdue")
            ok_member = next(m for m in digest.members if m.user_id == "user_ok")
            
            assert overdue_member.is_overdue is True
            assert ok_member.is_overdue is False

if __name__ == "__main__":
    pytest.main([__file__, "-v"])
