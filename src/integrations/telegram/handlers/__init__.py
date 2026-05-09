"""Telegram Handlers Package - Decomposed handlers for better maintainability.

Each handler module focuses on a single domain:
- base: Common utilities and base class
- daily: Daily report submission flow
- team: Team management (members, invites)
- settings: User and team settings
- jira: Jira integration and task matching
- analytics: Digests, sprint info, reports
"""
from src.integrations.telegram.handlers.base import BaseHandler
from src.integrations.telegram.handlers.daily import DailyHandlers
from src.integrations.telegram.handlers.team import TeamHandlers
from src.integrations.telegram.handlers.settings import SettingsHandlers
from src.integrations.telegram.handlers.jira import JiraHandlers
from src.integrations.telegram.handlers.analytics import AnalyticsHandlers
from src.integrations.telegram.handlers.main import TelegramHandlers

__all__ = [
    "BaseHandler",
    "DailyHandlers",
    "TeamHandlers",
    "SettingsHandlers",
    "JiraHandlers",
    "AnalyticsHandlers",
    "TelegramHandlers",
]
