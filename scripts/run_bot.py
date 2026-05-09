from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Optional

from sqlalchemy import text

# Ensure project root is on sys.path when running as `python scripts/run_bot.py`
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

LOG_DIR = PROJECT_ROOT / "reports"
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE = LOG_DIR / "bot_log.txt"

# File handler - all logs
file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
file_handler.setLevel(logging.DEBUG)
file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))

# Console handler - only important info (WARNING+)
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.WARNING)
console_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))

logging.basicConfig(
    level=logging.DEBUG,
    handlers=[file_handler, console_handler],
)
logger = logging.getLogger("bot")

from config.settings import load_settings  # noqa: E402
from db import models  # noqa: F401,E402 - ensure models are registered
from db.repositories import DailyReportRepository, TeamRepository  # noqa: E402
from db.session import Base, create_session_factory, health_check, session_scope  # noqa: E402
from src.application.daily.parser_router import ParserRouter  # noqa: E402
from src.application.daily.pipeline import DailyReportPipeline  # noqa: E402
from src.clients.qwen_client import QwenClient, QwenConfig  # noqa: E402
from src.integrations.jira.client import JiraClient, JiraConfig  # noqa: E402
from src.integrations.jira.service import JiraService  # noqa: E402
from src.integrations.telegram.bot import TelegramBot  # noqa: E402
from src.integrations.telegram.handlers import TelegramHandlers  # noqa: E402
from src.parsers import DailyParser, LLMDailyParser  # noqa: E402
from src.services.escalation_service import EscalationService  # noqa: E402
from src.services.invite_service import InviteService  # noqa: E402
from src.services.jira_integration_service import JiraIntegrationService  # noqa: E402
from src.services.jira_status_checker import JiraStatusChecker  # noqa: E402
from src.services.schedule_service import ScheduleService  # noqa: E402
from src.services.scheduler import DailySurveyScheduler, MissingReportsScheduler  # noqa: E402


def _load_env_file(path: Path = Path(".env")) -> None:
    """Simple .env loader, shared semantics with evaluation CLI."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip()
        # remove inline comments for unquoted values
        if value and not (value.startswith('"') or value.startswith("'")) and "#" in value:
            value = value.split("#", 1)[0].strip()
        value = value.strip('"').strip("'")
        if key:
            os.environ[key] = value


def build_pipeline(send_func) -> TelegramBot:
    _load_env_file()
    settings = load_settings()

    logger.info(
        "db_settings %s",
        json.dumps(
            {
                "host": settings.db.host,
                "port": settings.db.port,
                "name": settings.db.name,
                "user": settings.db.user,
                "password_set": bool(settings.db.password),
            }
        ),
    )

    engine, SessionLocal = create_session_factory(settings)
    Base.metadata.create_all(engine)

    _ensure_jira_schema(engine)
    if not health_check(engine):
        raise RuntimeError("DB health check failed")

    flags = {
        "telegram_allowed_users_count": len(settings.telegram.allowed_user_ids),
        "parser_use_llm": settings.parser.use_llm,
        "parser_llm_first": settings.parser.llm_first,
    }
    logger.info("settings_loaded %s", json.dumps(flags, ensure_ascii=False))

    heuristic_parser = DailyParser()
    llm_parser = None

    if settings.parser.use_llm and settings.qwen.token:
        qwen_client = QwenClient(
            QwenConfig(
                endpoint=settings.qwen.endpoint,
                token=settings.qwen.token,
                model=settings.qwen.model,
                max_new_tokens=settings.qwen.max_new_tokens,
                temperature=settings.qwen.temperature,
                top_p=settings.qwen.top_p,
                timeout=settings.qwen.timeout,
            )
        )
        llm_parser = LLMDailyParser(client=qwen_client)
    else:
        logger.info(
            "llm_disabled %s",
            json.dumps(
                {
                    "use_llm": settings.parser.use_llm,
                    "has_token": bool(settings.qwen.token),
                },
                ensure_ascii=False,
            ),
        )

    parser_router = ParserRouter(
        settings=settings.parser,
        llm_parser=llm_parser,
        heuristic_parser=heuristic_parser,
    )

    jira_service = None
    if all(
        [
            settings.jira.base_url,
            settings.jira.user,
            settings.jira.api_token,
            settings.jira.project_key,
        ]
    ):
        jira_config = JiraConfig(
            base_url=settings.jira.base_url,
            user=settings.jira.user,
            api_token=settings.jira.api_token,
            project_key=settings.jira.project_key,
            default_issue_type=settings.jira.default_issue_type,
        )
        jira_service = JiraService(JiraClient(jira_config), config=jira_config)
        logger.info("jira_enabled")
    else:
        logger.info("jira_disabled")

    schedule_service = ScheduleService(SessionLocal)
    invite_service = InviteService(SessionLocal)
    jira_integration_service = JiraIntegrationService(SessionLocal)

    def save_report(payload: dict) -> None:
        with session_scope(SessionLocal) as session:
            team_id_db = None
            if payload.get("team_id"):
                team = TeamRepository(session).get_by_key(payload["team_id"])
                team_id_db = team.id if team else None
            repo = DailyReportRepository(session)
            repo.create_report(
                team_id=team_id_db,
                user_id=payload["user_id"],
                report_date=payload["report_date"],
                raw_text=payload["raw_text"],
                parsed_json=payload["parsed_json"],
                jira_status=payload["jira_status"],
            )

    # Create status checker for Jira verification
    status_checker = JiraStatusChecker(jira_integration_service) if jira_integration_service else None
    
    # Create escalation service for critical blockers
    def send_escalation_notification(chat_id: int, text: str, reply_markup: dict):
        """Send escalation notification via Telegram."""
        try:
            send_func(chat_id, text, reply_markup)
        except Exception as e:
            logger.error(f"Failed to send escalation to {chat_id}: {e}")
    
    escalation_service = EscalationService(
        SessionLocal=SessionLocal,
        send_notification=send_escalation_notification,
    )
    
    pipeline = DailyReportPipeline(
        parser_router=parser_router,
        jira_service=jira_service,
        save_report=save_report,
        status_checker=status_checker,
        jira_integration_service=jira_integration_service,
        escalation_service=escalation_service,
    )
    handlers = TelegramHandlers(
        pipeline=pipeline,
        schedule_service=schedule_service,
        invite_service=invite_service,
        bot_username=settings.telegram.bot_username or "YourBot",
        jira_service=jira_integration_service,
        send_func=send_func,
    )
    bot = TelegramBot(handlers=handlers, allowed_user_ids=settings.telegram.allowed_user_ids)
    
    # Start schedulers
    scheduler = DailySurveyScheduler(schedule_service=schedule_service, send_func=send_func)
    scheduler.start()
    
    # Start missing reports scheduler (checks at 18:00)
    def send_func_with_keyboard(chat_id: str, text: str, keyboard: dict = None):
        send_func(chat_id, text, keyboard)
    
    missing_scheduler = MissingReportsScheduler(
        schedule_service=schedule_service,
        send_func=send_func_with_keyboard,
        SessionLocal=SessionLocal,
        check_time="18:00",
    )
    missing_scheduler.start()
    
    return bot


def _ensure_jira_schema(engine) -> None:
    try:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE team_members ADD COLUMN IF NOT EXISTS display_name VARCHAR(200)"))
            conn.execute(text("ALTER TABLE team_members ADD COLUMN IF NOT EXISTS jira_account_id VARCHAR(100)"))
            conn.execute(text("ALTER TABLE team_members ADD COLUMN IF NOT EXISTS jira_display_name VARCHAR(200)"))

            conn.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS team_jira_configs ("
                    "id SERIAL PRIMARY KEY,"
                    "team_id INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,"
                    "base_url VARCHAR(500) NOT NULL,"
                    "user_email VARCHAR(200) NOT NULL,"
                    "api_token_encrypted TEXT NOT NULL,"
                    "project_key VARCHAR(50) NOT NULL,"
                    "board_id INTEGER,"
                    "story_points_field VARCHAR(100),"
                    "is_active BOOLEAN DEFAULT TRUE,"
                    "created_at TIMESTAMP DEFAULT NOW(),"
                    "updated_at TIMESTAMP DEFAULT NOW(),"
                    "CONSTRAINT uq_team_jira_config UNIQUE (team_id)"
                    ")"
                )
            )
            conn.execute(text("CREATE INDEX IF NOT EXISTS idx_team_jira_configs_team_id ON team_jira_configs(team_id)"))
            conn.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS idx_team_members_jira_account "
                    "ON team_members(jira_account_id) WHERE jira_account_id IS NOT NULL"
                )
            )
            
            # Status mismatches table for Jira verification
            conn.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS status_mismatches ("
                    "id SERIAL PRIMARY KEY,"
                    "team_id INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,"
                    "report_id INTEGER REFERENCES daily_reports(id) ON DELETE CASCADE,"
                    "user_id VARCHAR(50) NOT NULL,"
                    "task_key VARCHAR(30) NOT NULL,"
                    "reported_status VARCHAR(30) NOT NULL,"
                    "jira_status VARCHAR(50),"
                    "jira_status_category VARCHAR(30),"
                    "mismatch_type VARCHAR(50) NOT NULL,"
                    "message TEXT,"
                    "resolved BOOLEAN DEFAULT FALSE,"
                    "created_at TIMESTAMP DEFAULT NOW()"
                    ")"
                )
            )
            conn.execute(text("CREATE INDEX IF NOT EXISTS idx_status_mismatches_team ON status_mismatches(team_id)"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS idx_status_mismatches_user ON status_mismatches(user_id)"))
    except Exception as exc:
        logger.warning("jira_schema_ensure_failed %s", exc)


async def _async_send_message(session, token: str, chat_id, text: str, reply_markup=None, parse_mode=None) -> None:
    """Send message using async aiohttp."""
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    data = {"chat_id": chat_id, "text": text}
    if reply_markup:
        data["reply_markup"] = json.dumps(reply_markup, ensure_ascii=False)
    if parse_mode:
        data["parse_mode"] = parse_mode
    
    try:
        async with session.post(url, data=data, timeout=10) as resp:
            if resp.status != 200:
                body = await resp.text()
                logger.error("telegram_sendMessage_error status=%s body=%s", resp.status, body[:200])
    except asyncio.TimeoutError:
        logger.error("telegram_sendMessage_timeout chat_id=%s", chat_id)
    except Exception as e:
        logger.error("telegram_sendMessage_error %s", e)


async def _async_edit_message(session, token: str, chat_id, message_id: int, text: str, reply_markup=None, parse_mode=None) -> None:
    """Edit message using async aiohttp."""
    url = f"https://api.telegram.org/bot{token}/editMessageText"
    data = {"chat_id": chat_id, "message_id": message_id, "text": text}
    if reply_markup:
        data["reply_markup"] = json.dumps(reply_markup, ensure_ascii=False)
    if parse_mode:
        data["parse_mode"] = parse_mode
    
    try:
        async with session.post(url, data=data, timeout=10) as resp:
            if resp.status == 400:
                body = await resp.text()
                if "message is not modified" not in body:
                    logger.error("telegram_editMessage_error body=%s", body[:200])
            elif resp.status != 200:
                body = await resp.text()
                logger.error("telegram_editMessage_error status=%s body=%s", resp.status, body[:200])
    except asyncio.TimeoutError:
        logger.error("telegram_editMessage_timeout chat_id=%s", chat_id)
    except Exception as e:
        logger.error("telegram_editMessage_error %s", e)


async def _process_update_async(session, bot: TelegramBot, token: str, update: dict) -> None:
    """Process a single update asynchronously."""
    start_time = time.time()
    update_id = update.get("update_id")
    
    try:
        # Process update (sync) - business logic stays sync for now
        payload = bot.process_update(update)
        if not payload:
            return
        
        chat_id = payload.get("chat_id")
        text = payload.get("text")
        reply_markup = payload.get("reply_markup")
        message_id = payload.get("message_id")
        parse_mode = payload.get("parse_mode")
        notify_lead = payload.get("notify_lead")
        broadcast = payload.get("broadcast") or []

        if not chat_id or not text:
            return
        
        # Send response asynchronously
        if message_id is not None:
            inline_markup = _extract_inline_markup(reply_markup)
            await _async_edit_message(session, token, chat_id, message_id, text, reply_markup=inline_markup, parse_mode=parse_mode)
        else:
            prepared_markup = _prepare_reply_markup(reply_markup)
            await _async_send_message(session, token, chat_id, text, reply_markup=prepared_markup, parse_mode=parse_mode)
        
        # Handle notifications concurrently
        tasks = []
        if notify_lead:
            tasks.append(_async_send_message(session, token, notify_lead.get("chat_id"), notify_lead.get("text"), reply_markup=None))
        
        for item in broadcast:
            tasks.append(_async_send_message(
                session, token,
                item.get("chat_id"),
                item.get("text"),
                reply_markup=_prepare_reply_markup(item.get("reply_markup")),
            ))
        
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        
        elapsed = time.time() - start_time
        logger.info("update_processed update_id=%s chat_id=%s elapsed=%.3fs", update_id, chat_id, elapsed)
        
    except Exception as update_exc:
        elapsed = time.time() - start_time
        logger.error("telegram_update_processing_error update_id=%s elapsed=%.3fs error=%s", update_id, elapsed, update_exc)


def _process_single_update(bot: TelegramBot, token: str, update: dict) -> None:
    """Process a single update in a thread pool worker (legacy sync fallback)."""
    start_time = time.time()
    update_id = update.get("update_id")
    
    try:
        payload = bot.process_update(update)
        if not payload:
            return
        
        chat_id = payload.get("chat_id")
        text = payload.get("text")
        reply_markup = payload.get("reply_markup")
        message_id = payload.get("message_id")
        parse_mode = payload.get("parse_mode")
        notify_lead = payload.get("notify_lead")
        broadcast = payload.get("broadcast") or []

        # Choose method: edit if message_id, else send
        if not chat_id or not text:
            return
        
        try:
            if message_id is not None:
                inline_markup = _extract_inline_markup(reply_markup)
                _edit_message(token, chat_id, message_id, text, reply_markup=inline_markup, parse_mode=parse_mode)
            else:
                prepared_markup = _prepare_reply_markup(reply_markup)
                _send_message(token, chat_id, text, reply_markup=prepared_markup, parse_mode=parse_mode)
            
            if notify_lead:
                _send_message(token, notify_lead.get("chat_id"), notify_lead.get("text"), reply_markup=None)
            
            if broadcast:
                for item in broadcast:
                    try:
                        _send_message(
                            token,
                            item.get("chat_id"),
                            item.get("text"),
                            reply_markup=_prepare_reply_markup(item.get("reply_markup")),
                        )
                    except Exception as broadcast_exc:
                        logger.error("telegram_broadcast_error chat_id=%s %s", item.get("chat_id"), broadcast_exc)
        except Exception as exc:
            logger.error("telegram_sendMessage_error %s", exc)
        
        # Log performance
        elapsed = time.time() - start_time
        logger.info(
            "update_processed update_id=%s chat_id=%s elapsed=%.3fs",
            update_id, chat_id, elapsed
        )
        
    except Exception as update_exc:
        elapsed = time.time() - start_time
        logger.error(
            "telegram_update_processing_error update_id=%s elapsed=%.3fs error=%s",
            update_id, elapsed, update_exc
        )


async def _async_poll_updates(bot: TelegramBot, token: str) -> None:
    """Async polling loop using aiohttp for concurrent user handling."""
    import aiohttp
    from aiohttp import ClientTimeout
    
    base_url = f"https://api.telegram.org/bot{token}"
    offset = None
    print("Bot started (async mode). Press Ctrl+C to stop.")
    logger.info("telegram_async_polling_started")
    consecutive_errors = 0
    max_consecutive_errors = 10
    
    # Create aiohttp session with timeout
    timeout = ClientTimeout(total=35, connect=10)
    connector = aiohttp.TCPConnector(limit=50)  # Connection pool
    
    async with aiohttp.ClientSession(timeout=timeout, connector=connector) as session:
        while True:
            try:
                params = {"timeout": 20}
                if offset is not None:
                    params["offset"] = offset
                url = base_url + "/getUpdates"
                
                async with session.get(url, params=params) as resp:
                    data = await resp.json()
                
                logger.info("telegram_updates count=%d", len(data.get("result", [])))
                consecutive_errors = 0
                
            except asyncio.CancelledError:
                logger.info("telegram_polling_cancelled")
                break
            except Exception as exc:
                consecutive_errors += 1
                logger.error("telegram_getUpdates_error %s (attempt %d)", exc, consecutive_errors)
                if consecutive_errors >= max_consecutive_errors:
                    logger.critical("too_many_consecutive_errors, sleeping 60s")
                    await asyncio.sleep(60)
                    consecutive_errors = 0
                else:
                    await asyncio.sleep(5)
                continue

            # Process all updates concurrently
            tasks = []
            for update in data.get("result", []):
                offset = update["update_id"] + 1
                task = asyncio.create_task(_process_update_async(session, bot, token, update))
                tasks.append(task)
            
            if tasks:
                # Wait for all with timeout, don't fail on individual errors
                done, pending = await asyncio.wait(tasks, timeout=30)
                for task in pending:
                    task.cancel()
                for task in done:
                    if task.exception():
                        logger.error("update_processing_failed %s", task.exception())
            
            await asyncio.sleep(0.5)


def _poll_updates(bot: TelegramBot, token: str) -> None:
    """Legacy sync polling (fallback if aiohttp not available)."""
    base_url = f"https://api.telegram.org/bot{token}"
    offset = None
    print("Bot started. Press Ctrl+C to stop.")
    logger.info("telegram_polling_started")
    consecutive_errors = 0
    max_consecutive_errors = 10
    
    # Thread pool for parallel update processing
    executor = ThreadPoolExecutor(max_workers=10, thread_name_prefix="update-worker")
    logger.info("thread_pool_initialized max_workers=10")
    
    while True:
        try:
            params = {"timeout": 20}
            if offset is not None:
                params["offset"] = offset
            url = base_url + "/getUpdates?" + urllib.parse.urlencode(params)
            with urllib.request.urlopen(url, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            logger.info("telegram_updates %s", json.dumps(data, ensure_ascii=False))
            consecutive_errors = 0  # Reset on success
        except KeyboardInterrupt:
            logger.info("telegram_polling_stopped_by_user")
            print("\nBot stopped by user.")
            print("Shutting down thread pool...")
            executor.shutdown(wait=True, cancel_futures=True)
            logger.info("thread_pool_shutdown_complete")
            break
        except Exception as exc:
            consecutive_errors += 1
            logger.error("telegram_getUpdates_error %s (attempt %d)", exc, consecutive_errors)
            if consecutive_errors >= max_consecutive_errors:
                logger.critical("too_many_consecutive_errors, sleeping 60s")
                time.sleep(60)
                consecutive_errors = 0
            else:
                time.sleep(5)
            continue

        # Submit all updates to thread pool for parallel processing
        futures = []
        for update in data.get("result", []):
            offset = update["update_id"] + 1
            future = executor.submit(_process_single_update, bot, token, update)
            futures.append(future)
        
        # Wait for all updates to complete (with timeout)
        for future in as_completed(futures, timeout=30):
            try:
                future.result()
            except Exception as exc:
                logger.error("update_processing_failed %s", exc)
        time.sleep(1)


def _prepare_reply_markup(rm):
    if not rm:
        return None
    if "keyboard" in rm:
        return {
            "keyboard": rm["keyboard"],
            "resize_keyboard": rm.get("resize_keyboard", True),
            "one_time_keyboard": rm.get("one_time_keyboard", False),
        }
    if "inline_keyboard" in rm:
        return {"inline_keyboard": rm["inline_keyboard"]}
    return None


def _extract_inline_markup(rm):
    if not rm:
        return None
    if "inline_keyboard" in rm:
        return {"inline_keyboard": rm["inline_keyboard"]}
    return None


def _send_message(token: str, chat_id: str | int, text: str, reply_markup=None, parse_mode=None) -> None:
    base_url = f"https://api.telegram.org/bot{token}"
    send_url = base_url + "/sendMessage"
    data = {"chat_id": chat_id, "text": text}
    if reply_markup:
        data["reply_markup"] = json.dumps(reply_markup, ensure_ascii=False)
    if parse_mode:
        data["parse_mode"] = parse_mode
    body = urllib.parse.urlencode(data).encode("utf-8")
    req = urllib.request.Request(send_url, data=body, method="POST")
    urllib.request.urlopen(req, timeout=10).read()


def _edit_message(token: str, chat_id: str | int, message_id: int, text: str, reply_markup=None, parse_mode=None) -> None:
    base_url = f"https://api.telegram.org/bot{token}"
    edit_url = base_url + "/editMessageText"
    data = {"chat_id": chat_id, "message_id": message_id, "text": text}
    if reply_markup:
        data["reply_markup"] = json.dumps(reply_markup, ensure_ascii=False)
    if parse_mode:
        data["parse_mode"] = parse_mode
    body = urllib.parse.urlencode(data).encode("utf-8")
    req = urllib.request.Request(edit_url, data=body, method="POST")
    try:
        urllib.request.urlopen(req, timeout=10).read()
    except urllib.error.HTTPError as e:
        if e.code == 400:
            # Read actual error from Telegram
            error_body = e.read().decode("utf-8", errors="replace")
            if "message is not modified" in error_body:
                logger.debug("editMessageText skipped (content unchanged)")
            else:
                logger.error(f"editMessageText failed: {error_body}")
        else:
            raise


def main():
    _load_env_file()
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        print("Укажите TELEGRAM_BOT_TOKEN в .env/переменных окружения.")
        return
    bot = build_pipeline(lambda chat_id, text: _send_message(token, chat_id, text))
    
    # Try async mode first (better for concurrent users)
    try:
        import aiohttp  # noqa: F401
        print("Using async mode with aiohttp...")
        asyncio.run(_async_poll_updates(bot, token))
    except ImportError:
        print("aiohttp not installed, falling back to sync mode...")
        print("Install aiohttp for better concurrent user handling: pip install aiohttp")
        _poll_updates(bot, token)
    except KeyboardInterrupt:
        print("\nBot stopped by user.")


if __name__ == "__main__":
    main()
