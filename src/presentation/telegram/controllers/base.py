"""Base Controller - Common functionality for all controllers."""
from __future__ import annotations

from abc import ABC
from dataclasses import dataclass
from typing import Dict, Optional, Any


@dataclass
class Response:
    """Standard response from controllers."""
    chat_id: int
    text: str
    reply_markup: Optional[Dict] = None
    message_id: Optional[int] = None  # If set, edit instead of send
    parse_mode: Optional[str] = None
    broadcast: Optional[list] = None  # Additional messages to send
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to payload dict for Telegram API."""
        payload = {
            "chat_id": self.chat_id,
            "text": self.text,
        }
        if self.reply_markup:
            payload["reply_markup"] = self.reply_markup
        if self.message_id:
            payload["message_id"] = self.message_id
        if self.parse_mode:
            payload["parse_mode"] = self.parse_mode
        return payload


@dataclass
class Context:
    """Request context for controllers."""
    chat_id: int
    user_id: str
    message_id: Optional[int] = None
    action: Optional[str] = None
    text: Optional[str] = None
    data: Optional[Dict] = None


class BaseController(ABC):
    """Base class for all controllers.
    
    Follows Single Responsibility: each controller handles one domain.
    Follows Open/Closed: new controllers can be added without modifying existing.
    """
    
    def __init__(self, container):
        """Initialize with DI container."""
        self.container = container
    
    def _response(
        self,
        chat_id: int,
        text: str,
        reply_markup: Optional[Dict] = None,
        message_id: Optional[int] = None,
    ) -> Response:
        """Create a standard response."""
        return Response(
            chat_id=chat_id,
            text=text,
            reply_markup=reply_markup,
            message_id=message_id,
        )
    
    def _error(self, chat_id: int, message: str, message_id: Optional[int] = None) -> Response:
        """Create an error response."""
        return Response(
            chat_id=chat_id,
            text=f"❌ {message}",
            message_id=message_id,
        )
    
    def _success(self, chat_id: int, message: str, message_id: Optional[int] = None) -> Response:
        """Create a success response."""
        return Response(
            chat_id=chat_id,
            text=f"✅ {message}",
            message_id=message_id,
        )


__all__ = ["BaseController", "Response", "Context"]
