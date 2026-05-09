"""Action Router - Routes actions to controllers (Open/Closed Principle).

Instead of a giant if/elif chain, actions are registered with handlers.
Adding new actions = registering new handlers (no modification of existing code).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Callable, Dict, Optional, Any

from src.presentation.telegram.controllers.base import Response, Context


class ActionHandler(ABC):
    """Base class for action handlers."""
    
    @abstractmethod
    def handle(self, ctx: Context) -> Response:
        """Handle the action."""
        ...


class ActionRouter:
    """Routes callback actions to appropriate handlers.
    
    Follows Open/Closed Principle:
    - Open for extension: new actions can be registered without modifying router
    - Closed for modification: existing routing logic doesn't change
    
    Usage:
        router = ActionRouter()
        router.register("menu:daily", daily_controller.handle_daily_start)
        router.register("menu:team", team_controller.handle_team_menu)
        
        # With prefix matching
        router.register_prefix("team:member:", team_controller.handle_member_details)
        
        response = router.route(action, context)
    """
    
    def __init__(self):
        self._handlers: Dict[str, Callable[[Context], Response]] = {}
        self._prefix_handlers: Dict[str, Callable[[Context, str], Response]] = {}
        self._default_handler: Optional[Callable[[Context], Response]] = None
    
    def register(self, action: str, handler: Callable[[Context], Response]) -> "ActionRouter":
        """Register a handler for an exact action match."""
        self._handlers[action] = handler
        return self
    
    def register_prefix(
        self,
        prefix: str,
        handler: Callable[[Context, str], Response],
    ) -> "ActionRouter":
        """Register a handler for actions starting with a prefix.
        
        The handler receives the context and the suffix (action without prefix).
        """
        self._prefix_handlers[prefix] = handler
        return self
    
    def set_default(self, handler: Callable[[Context], Response]) -> "ActionRouter":
        """Set default handler for unmatched actions."""
        self._default_handler = handler
        return self
    
    def route(self, action: str, ctx: Context) -> Optional[Response]:
        """Route an action to its handler.
        
        Priority:
        1. Exact match
        2. Prefix match (longest prefix first)
        3. Default handler
        """
        # 1. Exact match
        if action in self._handlers:
            return self._handlers[action](ctx)
        
        # 2. Prefix match (sorted by length, longest first)
        for prefix in sorted(self._prefix_handlers.keys(), key=len, reverse=True):
            if action.startswith(prefix):
                suffix = action[len(prefix):]
                return self._prefix_handlers[prefix](ctx, suffix)
        
        # 3. Default handler
        if self._default_handler:
            return self._default_handler(ctx)
        
        return None
    
    def has_handler(self, action: str) -> bool:
        """Check if an action has a registered handler."""
        if action in self._handlers:
            return True
        for prefix in self._prefix_handlers:
            if action.startswith(prefix):
                return True
        return False


class MessageRouter:
    """Routes text messages based on state and content.
    
    Follows Open/Closed Principle for message handling.
    """
    
    def __init__(self):
        self._state_handlers: Dict[str, Callable[[Context], Response]] = {}
        self._command_handlers: Dict[str, Callable[[Context], Response]] = {}
        self._button_handlers: Dict[str, Callable[[Context], Response]] = {}
        self._default_handler: Optional[Callable[[Context], Response]] = None
    
    def register_state(
        self,
        state: str,
        handler: Callable[[Context], Response],
    ) -> "MessageRouter":
        """Register handler for a specific FSM state."""
        self._state_handlers[state] = handler
        return self
    
    def register_command(
        self,
        command: str,
        handler: Callable[[Context], Response],
    ) -> "MessageRouter":
        """Register handler for a /command."""
        self._command_handlers[command.lower()] = handler
        return self
    
    def register_button(
        self,
        button_text: str,
        handler: Callable[[Context], Response],
    ) -> "MessageRouter":
        """Register handler for a reply keyboard button."""
        self._button_handlers[button_text] = handler
        return self
    
    def set_default(self, handler: Callable[[Context], Response]) -> "MessageRouter":
        """Set default handler for unmatched messages."""
        self._default_handler = handler
        return self
    
    def route(self, ctx: Context, current_state: str) -> Optional[Response]:
        """Route a message to its handler.
        
        Priority:
        1. State-specific handler (if in a waiting state)
        2. Command handler (/start, /help, etc.)
        3. Button handler (reply keyboard buttons)
        4. Default handler
        """
        text = ctx.text or ""
        
        # 1. State-specific handler
        if current_state in self._state_handlers:
            return self._state_handlers[current_state](ctx)
        
        # 2. Command handler
        if text.startswith("/"):
            command = text.split()[0].lower()
            if command in self._command_handlers:
                return self._command_handlers[command](ctx)
        
        # 3. Button handler
        if text in self._button_handlers:
            return self._button_handlers[text](ctx)
        
        # 4. Default handler
        if self._default_handler:
            return self._default_handler(ctx)
        
        return None


__all__ = ["ActionRouter", "MessageRouter", "ActionHandler"]
