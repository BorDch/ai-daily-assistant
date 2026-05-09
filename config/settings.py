from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional


def _load_dotenv_if_present(dotenv_path: str = ".env") -> None:
    path = os.path.join(os.path.dirname(os.path.dirname(__file__)), dotenv_path)
    if not os.path.exists(path):
        return

    try:
        with open(path, "r", encoding="utf-8") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = value
    except OSError:
        return


def _get_env(name: str, default: Optional[str] = None) -> Optional[str]:
    value = os.environ.get(name, default)
    return value if value not in ("", None) else default


@dataclass
class TelegramSettings:
    bot_token: str
    allowed_user_ids: tuple[int, ...] = ()
    webhook_secret: Optional[str] = None
    bot_username: Optional[str] = None


@dataclass
class JiraSettings:
    base_url: str
    user: str
    api_token: str
    project_key: str
    default_issue_type: str = "Task"


@dataclass
class QwenSettings:
    endpoint: str
    token: str
    model: str = "Qwen/Qwen2.5-32B"
    max_new_tokens: int = 512
    temperature: float = 0.0
    top_p: Optional[float] = None
    timeout: int = 20


@dataclass
class ParserSettings:
    use_llm: bool = True
    llm_first: bool = True  # if False, try heuristic then llm


@dataclass
class DBSettings:
    host: str
    port: int
    name: str
    user: str
    password: str


@dataclass
class AppSettings:
    telegram: TelegramSettings
    jira: JiraSettings
    qwen: QwenSettings
    parser: ParserSettings
    db: DBSettings


def load_settings() -> AppSettings:
    """Centralized config loader from environment variables."""
    _load_dotenv_if_present()
    telegram = TelegramSettings(
        bot_token=_get_env("TELEGRAM_BOT_TOKEN", "") or "",
        allowed_user_ids=tuple(
            int(x) for x in (_get_env("TELEGRAM_ALLOWED_USERS", "") or "").split(",") if x.strip()
        ),
        webhook_secret=_get_env("TELEGRAM_WEBHOOK_SECRET"),
        bot_username=_get_env("TELEGRAM_BOT_USERNAME"),
    )
    jira = JiraSettings(
        base_url=_get_env("JIRA_BASE_URL", "") or "",
        user=_get_env("JIRA_USER", "") or "",
        api_token=_get_env("JIRA_API_TOKEN", "") or "",
        project_key=_get_env("JIRA_PROJECT_KEY", "") or "",
        default_issue_type=_get_env("JIRA_ISSUE_TYPE", "Task"),
    )
    qwen = QwenSettings(
        endpoint=_get_env(
            "QWEN_API_ENDPOINT",
            "https://your-qwen-endpoint/v1",
        ),
        token=_get_env("QWEN_API_TOKEN", "") or "",
        model=_get_env("QWEN_MODEL", "Qwen/Qwen2.5-32B") or "Qwen/Qwen2.5-32B",
        max_new_tokens=int(_get_env("QWEN_MAX_NEW_TOKENS", 512) or 512),
        temperature=float(_get_env("QWEN_TEMPERATURE", 0.0) or 0.0),
        top_p=float(_get_env("QWEN_TOP_P", 0.0) or 0.0) if _get_env("QWEN_TOP_P") else None,
        timeout=int(_get_env("QWEN_TIMEOUT", 20) or 20),
    )
    parser = ParserSettings(
        use_llm=(_get_env("PARSER_USE_LLM", "true").lower() != "false"),
        llm_first=(_get_env("PARSER_LLM_FIRST", "true").lower() != "false"),
    )
    db = DBSettings(
        host=_get_env("DB_HOST", "localhost") or "localhost",
        port=int(_get_env("DB_PORT", 5432) or 5432),
        name=_get_env("DB_NAME", "ai_daily_assistant") or "ai_daily_assistant",
        user=_get_env("DB_USER", "postgres") or "postgres",
        password=_get_env("DB_PASSWORD", "") or "",
    )
    return AppSettings(telegram=telegram, jira=jira, qwen=qwen, parser=parser, db=db)


__all__ = [
    "AppSettings",
    "TelegramSettings",
    "JiraSettings",
    "QwenSettings",
    "ParserSettings",
    "DBSettings",
    "load_settings",
]
