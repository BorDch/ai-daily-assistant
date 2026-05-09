"""Telegram Handlers - Redirect to decomposed handlers package.

The monolithic handlers.py (1767 lines) has been decomposed into:
- handlers/base.py      - Base class, FSM, utilities
- handlers/daily.py     - Daily report submission flow
- handlers/team.py      - Team management, members, invites
- handlers/settings.py  - User and team settings
- handlers/jira.py      - Jira integration
- handlers/analytics.py - Digests, sprint analytics
- handlers/main.py      - Main router composing all handlers

This file provides backward compatibility for existing imports.
"""
from src.integrations.telegram.handlers.main import TelegramHandlers

__all__ = ["TelegramHandlers"]
