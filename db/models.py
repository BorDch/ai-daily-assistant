from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)

from db.session import Base


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    tg_id = Column(String(50), unique=True, nullable=False)
    username = Column(String(100))
    first_name = Column(String(100))
    last_name = Column(String(100))
    created_at = Column(DateTime, default=datetime.utcnow)


class Team(Base):
    __tablename__ = "teams"
    id = Column(Integer, primary_key=True)
    team_key = Column(String(100), unique=True, nullable=False)
    name = Column(String(200), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class TeamConfig(Base):
    __tablename__ = "team_configs"
    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False)
    daily_time = Column(String(10), default="10:00")
    timezone = Column(String(100), default="UTC")
    poll_days = Column(Integer, default=0b0111110)  # Bitmask: Mon=1, Tue=2, Wed=4, Thu=8, Fri=16, Sat=32, Sun=64. Default=Mon-Fri
    poll_enabled = Column(Boolean, default=True)  # Master switch for polls
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (UniqueConstraint("team_id", name="uq_team_config_team"),)


class TeamMember(Base):
    __tablename__ = "team_members"
    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(String(50), nullable=False)  # tg_id
    display_name = Column(String(200), nullable=True)  # Custom display name set by user/teamlead
    role = Column(String(20), default="dev")  # teamlead | dev | qa
    should_report = Column(Boolean, default=True)
    status = Column(String(20), default="active")  # active | inactive | pending
    joined_at = Column(DateTime, default=datetime.utcnow)
    last_report_at = Column(DateTime, nullable=True)
    # Telegram profile data (auto-synced)
    tg_username = Column(String(100), nullable=True)  # @username without @
    tg_first_name = Column(String(100), nullable=True)
    tg_last_name = Column(String(100), nullable=True)
    # Jira integration
    jira_account_id = Column(String(100), nullable=True)  # Atlassian accountId
    jira_display_name = Column(String(200), nullable=True)  # "John Doe"
    jira_email = Column(String(200), nullable=True)  # Email used for Jira linking

    __table_args__ = (UniqueConstraint("team_id", "user_id", name="uq_team_member"),)


class Invite(Base):
    __tablename__ = "invites"
    id = Column(Integer, primary_key=True)
    token = Column(String(64), unique=True, nullable=False)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False)
    created_by = Column(String(50), nullable=False)  # tg_id
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False)
    max_uses = Column(Integer, default=10)
    used_count = Column(Integer, default=0)
    default_role = Column(String(20), default="dev")

    __table_args__ = (
        CheckConstraint("max_uses >= 0", name="ck_invites_max_uses"),
        CheckConstraint("used_count >= 0", name="ck_invites_used_count"),
    )


class DailyReport(Base):
    __tablename__ = "daily_reports"
    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=True)
    user_id = Column(String(50), nullable=False)  # tg_id
    report_date = Column(Date, nullable=False)
    raw_text = Column(Text, nullable=False)
    parsed_json = Column(JSON, nullable=True)
    jira_sync_result = Column(JSON, nullable=True)  # JiraMatchResult for each item
    risks = Column(JSON, nullable=True)  # List of detected risks
    jira_status = Column(String(20), default="skipped")  # synced | error | skipped
    created_at = Column(DateTime, default=datetime.utcnow)


class TeamJiraConfig(Base):
    """Per-team Jira configuration for multi-tenant support."""
    __tablename__ = "team_jira_configs"
    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False)
    base_url = Column(String(500), nullable=False)  # https://company.atlassian.net
    user_email = Column(String(200), nullable=False)  # email for Basic Auth
    api_token_encrypted = Column(Text, nullable=False)  # encrypted token
    project_key = Column(String(50), nullable=False)  # PROJECT
    board_id = Column(Integer, nullable=True)  # for Scrum sprints
    story_points_field = Column(String(100), nullable=True)  # customfield_10016
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (UniqueConstraint("team_id", name="uq_team_jira_config"),)


class Blocker(Base):
    """Blockers reported in daily reports."""
    __tablename__ = "blockers"
    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False)
    reported_by = Column(String(50), nullable=False)  # user_id (tg_id)
    report_id = Column(Integer, ForeignKey("daily_reports.id", ondelete="SET NULL"), nullable=True)
    description = Column(Text, nullable=False)
    severity = Column(String(20), nullable=True)  # critical | high | medium | low
    blocker_type = Column(String(30), nullable=True)  # infrastructure | dependency | external | technical | unclear
    related_jira_key = Column(String(30), nullable=True)  # e.g., NEUR-42
    jira_ticket_key = Column(String(30), nullable=True)  # Created ticket key
    status = Column(String(20), default="active")  # active | resolved | dismissed
    escalated_at = Column(DateTime, nullable=True)
    resolved_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class StatusMismatch(Base):
    """Mismatches between daily report and Jira status."""
    __tablename__ = "status_mismatches"
    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False)
    report_id = Column(Integer, ForeignKey("daily_reports.id", ondelete="CASCADE"), nullable=True)
    user_id = Column(String(50), nullable=False)  # tg_id
    task_key = Column(String(30), nullable=False)  # e.g., NEUR-42
    reported_status = Column(String(30), nullable=False)  # done, in_progress, starting
    jira_status = Column(String(50), nullable=True)  # Jira status name
    jira_status_category = Column(String(30), nullable=True)  # To Do, In Progress, Done
    mismatch_type = Column(String(50), nullable=False)  # status_done_not_done, out_of_sprint, etc.
    message = Column(Text, nullable=True)
    resolved = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


__all__ = ["User", "Team", "TeamMember", "TeamConfig", "Invite", "DailyReport", "TeamJiraConfig", "Blocker", "StatusMismatch"]
