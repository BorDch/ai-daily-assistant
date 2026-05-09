from __future__ import annotations


class CoreError(Exception):
    """Базовая ошибка для домена и интеграций."""


class ParserError(CoreError):
    """Ошибки парсинга ежедневок."""


class IntegrationError(CoreError):
    """Ошибки интеграции с внешними системами (Jira, LLM, Telegram)."""


class ConfigError(CoreError):
    """Проблемы с конфигурацией или .env."""


__all__ = ["CoreError", "ParserError", "IntegrationError", "ConfigError"]

