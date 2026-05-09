"""Application Bootstrap - Wires up all dependencies for Clean Architecture.

This is the composition root where all dependencies are assembled.
Run this at application startup to create the fully configured container.
"""
from __future__ import annotations

from typing import Optional

from src.container import Container, ContainerConfig
from src.infrastructure.persistence import (
    SQLAlchemyTeamRepository,
    SQLAlchemyReportRepository,
    SQLAlchemyInviteRepository,
)
from src.infrastructure.adapters import CompositeParserAdapter
from src.presentation.telegram import (
    ActionRouter,
    MessageRouter,
    StateManager,
    DailyController,
    TeamController,
    SettingsController,
)
from src.presentation.telegram.controllers.base import Context, Response


class Application:
    """Main application class with all components wired up.
    
    Usage:
        app = Application.create(session_local, bot_username="YourAssistantBot")
        
        # Handle callback action
        response = app.handle_action(chat_id, user_id, action, message_id)
        
        # Handle text message
        response = app.handle_message(chat_id, user_id, text)
    """
    
    def __init__(
        self,
        container: Container,
        state_manager: StateManager,
        action_router: ActionRouter,
        message_router: MessageRouter,
    ):
        self.container = container
        self.state_manager = state_manager
        self.action_router = action_router
        self.message_router = message_router
    
    @classmethod
    def create(
        cls,
        session_local,
        bot_username: str = "YourAssistantBot",
        use_llm: bool = True,
        jira_enabled: bool = True,
    ) -> "Application":
        """Factory method to create fully configured application."""
        
        # 1. Create configuration
        config = ContainerConfig(
            bot_username=bot_username,
            jira_enabled=jira_enabled,
            llm_enabled=use_llm,
        )
        
        # 2. Create container
        container = Container(config)
        
        # 3. Create infrastructure components
        team_repository = SQLAlchemyTeamRepository(session_local)
        report_repository = SQLAlchemyReportRepository(session_local)
        invite_repository = SQLAlchemyInviteRepository(session_local)
        report_parser = CompositeParserAdapter(use_llm=use_llm)
        
        # 4. Initialize container with dependencies
        container.initialize(
            team_repository=team_repository,
            report_repository=report_repository,
            invite_repository=invite_repository,
            report_parser=report_parser,
            jira_gateway=None,  # Would inject JiraGateway here
            llm_gateway=None,   # Would inject LLMGateway here
        )
        
        # 5. Create state manager
        state_manager = StateManager()
        
        # 6. Create controllers
        daily_controller = DailyController(container, state_manager)
        team_controller = TeamController(container, state_manager)
        settings_controller = SettingsController(container, state_manager)
        
        # 7. Create and configure routers
        action_router = cls._configure_action_router(
            daily_controller,
            team_controller,
            settings_controller,
        )
        
        message_router = cls._configure_message_router(
            daily_controller,
            team_controller,
            settings_controller,
            state_manager,
        )
        
        return cls(
            container=container,
            state_manager=state_manager,
            action_router=action_router,
            message_router=message_router,
        )
    
    @staticmethod
    def _configure_action_router(
        daily_controller: DailyController,
        team_controller: TeamController,
        settings_controller: SettingsController,
    ) -> ActionRouter:
        """Configure action router with all handlers."""
        router = ActionRouter()
        
        # Daily actions
        router.register("menu:daily", daily_controller.handle_daily_start)
        router.register("confirm", daily_controller.handle_confirm)
        router.register("edit", daily_controller.handle_edit)
        
        # Jira confirmation actions
        router.register_prefix("jira_confirm:", lambda ctx, suffix: (
            daily_controller.handle_jira_confirm(ctx, *suffix.split(":"))
        ))
        router.register_prefix("jira_reject:", lambda ctx, suffix: (
            daily_controller.handle_jira_reject(ctx, int(suffix))
        ))
        router.register_prefix("jira_select:", lambda ctx, suffix: (
            daily_controller.handle_jira_confirm(ctx, *suffix.split(":"))
        ))
        
        # Team actions
        router.register("menu:team", team_controller.handle_team_menu)
        router.register("team:members", team_controller.handle_members_list)
        router.register_prefix("team:member:", lambda ctx, suffix: (
            team_controller.handle_member_details(ctx, suffix)
        ))
        router.register_prefix("team:invite:", lambda ctx, suffix: (
            team_controller.handle_create_invite(ctx, suffix)
        ))
        router.register_prefix("member:role:", lambda ctx, suffix: (
            team_controller.handle_change_role(ctx, *suffix.split(":"))
        ))
        
        # Settings actions
        router.register("menu:settings", settings_controller.handle_settings_menu)
        router.register("settings:on", lambda ctx: settings_controller.handle_toggle_participation(ctx, True))
        router.register("settings:off", lambda ctx: settings_controller.handle_toggle_participation(ctx, False))
        router.register_prefix("settings:time:", lambda ctx, suffix: (
            settings_controller.handle_set_time(ctx, suffix)
        ))
        router.register_prefix("settings:tz:", lambda ctx, suffix: (
            settings_controller.handle_set_timezone(ctx, suffix)
        ))
        
        return router
    
    @staticmethod
    def _configure_message_router(
        daily_controller: DailyController,
        team_controller: TeamController,
        settings_controller: SettingsController,
        state_manager: StateManager,
    ) -> MessageRouter:
        """Configure message router with all handlers."""
        router = MessageRouter()
        
        # State-specific handlers
        router.register_state(
            StateManager.STATE_AWAITING_DAILY,
            daily_controller.handle_daily_input,
        )
        
        # Command handlers
        router.register_command("/start", lambda ctx: Response(
            chat_id=ctx.chat_id,
            text="👋 Привет! Я помогу собрать daily-отчёты.",
        ))
        router.register_command("/daily", daily_controller.handle_daily_start)
        router.register_command("/help", lambda ctx: Response(
            chat_id=ctx.chat_id,
            text="📚 Справка\n\n/daily - заполнить отчёт\n/menu - главное меню",
        ))
        
        # Reply keyboard button handlers
        router.register_button("🏠 Меню", lambda ctx: Response(
            chat_id=ctx.chat_id,
            text="Главное меню",
            reply_markup={"inline_keyboard": [
                [{"text": "📝 Daily", "callback_data": "menu:daily"}],
                [{"text": "👥 Команда", "callback_data": "menu:team"}],
                [{"text": "⚙️ Настройки", "callback_data": "menu:settings"}],
            ]},
        ))
        router.register_button("📝 Daily", daily_controller.handle_daily_start)
        
        return router
    
    def handle_action(
        self,
        chat_id: int,
        user_id: str,
        action: str,
        message_id: Optional[int] = None,
    ) -> Optional[Response]:
        """Handle a callback action."""
        ctx = Context(
            chat_id=chat_id,
            user_id=user_id,
            message_id=message_id,
            action=action,
        )
        return self.action_router.route(action, ctx)
    
    def handle_message(
        self,
        chat_id: int,
        user_id: str,
        text: str,
    ) -> Optional[Response]:
        """Handle a text message."""
        ctx = Context(
            chat_id=chat_id,
            user_id=user_id,
            text=text,
        )
        current_state = self.state_manager.get_state(user_id)
        return self.message_router.route(ctx, current_state)


__all__ = ["Application"]
