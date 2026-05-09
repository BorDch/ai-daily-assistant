from __future__ import annotations

import json
import logging
import traceback

from typing import Dict, Optional

from src.integrations.telegram.handlers import TelegramHandlers

logger = logging.getLogger(__name__)


class TelegramBot:
    """Framework-agnostic wrapper that routes updates to handlers."""

    def __init__(self, handlers: TelegramHandlers, allowed_user_ids: tuple[int, ...] = ()):
        self.handlers = handlers
        self.allowed_user_ids = allowed_user_ids

    def process_update(self, update: Dict) -> Optional[Dict]:
        """Process update with error handling to prevent crashes."""
        try:
            return self._process_update_internal(update)
        except Exception as e:
            logger.error("process_update_error: %s\n%s", e, traceback.format_exc())
            # Try to extract chat_id for error response
            chat_id = None
            if "callback_query" in update:
                chat_id = update["callback_query"].get("message", {}).get("chat", {}).get("id")
            elif "message" in update:
                chat_id = update["message"].get("chat", {}).get("id")
            
            if chat_id:
                return {
                    "chat_id": chat_id,
                    "text": "Произошла ошибка. Попробуйте ещё раз или обратитесь к администратору.",
                }
            return None

    def _process_update_internal(self, update: Dict) -> Optional[Dict]:
        """Internal update processing."""
        # callback query (кнопки с callback_data)
        if "callback_query" in update:
            cq = update["callback_query"]
            data = cq.get("data") or ""
            message = cq.get("message") or {}
            chat_id = message.get("chat", {}).get("id")
            msg_id = message.get("message_id")
            from_user = cq.get("from", {})
            user_id = str(from_user.get("id", ""))

            if not chat_id or not user_id:
                return None

            if self.allowed_user_ids and int(user_id) not in self.allowed_user_ids:
                return {"chat_id": chat_id, "text": "Доступ к этому боту ограничен."}

            # Auto-sync Telegram profile data
            self._sync_telegram_profile(user_id, from_user)

            return self.handlers.handle_action(chat_id, user_id, data, message_id=msg_id)

        # usual message (текстовые сообщения от пользователя)
        message = update.get("message") or {}
        chat = message.get("chat", {})
        chat_id = chat.get("id")
        from_user = message.get("from", {})
        user_id = str(from_user.get("id", ""))
        text = message.get("text") or ""

        if not chat_id or not user_id:
            return None

        if self.allowed_user_ids and int(user_id) not in self.allowed_user_ids:
            return {"chat_id": chat_id, "text": "Доступ к этому боту ограничен."}

        # Auto-sync Telegram profile data
        self._sync_telegram_profile(user_id, from_user)

        return self.handlers.handle_message(chat_id, user_id, text)

    def _sync_telegram_profile(self, user_id: str, from_user: Dict) -> None:
        """Auto-sync Telegram profile data on every update."""
        if not from_user:
            return
        try:
            self.handlers.sync_telegram_profile(
                user_id,
                first_name=from_user.get("first_name"),
                last_name=from_user.get("last_name"),
                username=from_user.get("username"),
            )
        except Exception as e:
            logger.debug("sync_telegram_profile_error: %s", e)

    def send_response(self, payload: Dict) -> None:
        """
        Отправить ответ в Telegram.
        Если есть message_id → editMessageText (редактируем сообщение).
        Если нет → sendMessage (новое сообщение).
        """
        if payload.get("message_id"):
            self._send_edit_message(payload)
        else:
            self._send_message(payload)

    def _send_message(self, payload: Dict) -> None:
        """Отправить новое сообщение (sendMessage)."""
        body = {
            "method": "sendMessage",
            "chat_id": payload["chat_id"],
            "text": payload["text"],
        }

        if "reply_markup" in payload:
            body["reply_markup"] = payload["reply_markup"]

        logger.debug(f"sendMessage: {body}")
        print(json.dumps(body, ensure_ascii=False))

    def _send_edit_message(self, payload: Dict) -> None:
        """Редактировать существующее сообщение (editMessageText)."""
        body = {
            "method": "editMessageText",
            "chat_id": payload["chat_id"],
            "message_id": payload["message_id"],
            "text": payload["text"],
        }

        if "reply_markup" in payload:
            body["reply_markup"] = payload["reply_markup"]

        logger.debug(f"editMessageText: {body}")
        print(json.dumps(body, ensure_ascii=False))

    def _send_response(self, payload: Dict) -> None:
        """Legacy method for backwards compatibility."""
        self.send_response(payload)


__all__ = ["TelegramBot"]
