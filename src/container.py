"""Dependency Injection Container.

Implements Dependency Inversion Principle by wiring up all dependencies.
All concrete implementations are created here and injected into use cases.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from src.domain.ports.repositories import ITeamRepository, IReportRepository, IInviteRepository
from src.domain.ports.gateways import IJiraGateway, ILLMGateway

from src.application.use_cases.daily.submit_report import SubmitDailyReportUseCase, IReportParser
from src.application.use_cases.daily.match_tasks import MatchTasksToJiraUseCase
from src.application.use_cases.team.manage_members import ManageTeamMembersUseCase
from src.application.use_cases.team.create_invite import CreateInviteUseCase


@dataclass
class ContainerConfig:
    """Configuration for the DI container."""
    database_url: str = ""
    bot_username: str = "YourAssistantBot"
    jira_enabled: bool = True
    llm_enabled: bool = True


class Container:
    """Dependency Injection Container.
    
    Follows Dependency Inversion Principle:
    - High-level modules (use cases) don't depend on low-level modules (repositories)
    - Both depend on abstractions (interfaces/ports)
    
    Usage:
        container = Container(config)
        container.initialize(session_local, jira_service, llm_client)
        
        # Get use cases
        submit_report = container.submit_report_use_case
        manage_members = container.manage_members_use_case
    """
    
    def __init__(self, config: ContainerConfig):
        self.config = config
        
        # Repositories (will be set during initialization)
        self._team_repository: Optional[ITeamRepository] = None
        self._report_repository: Optional[IReportRepository] = None
        self._invite_repository: Optional[IInviteRepository] = None
        
        # Gateways (will be set during initialization)
        self._jira_gateway: Optional[IJiraGateway] = None
        self._llm_gateway: Optional[ILLMGateway] = None
        
        # Parser
        self._report_parser: Optional[IReportParser] = None
        
        # Use cases (lazy initialized)
        self._submit_report_use_case: Optional[SubmitDailyReportUseCase] = None
        self._match_tasks_use_case: Optional[MatchTasksToJiraUseCase] = None
        self._manage_members_use_case: Optional[ManageTeamMembersUseCase] = None
        self._create_invite_use_case: Optional[CreateInviteUseCase] = None
    
    def initialize(
        self,
        team_repository: ITeamRepository,
        report_repository: IReportRepository,
        invite_repository: IInviteRepository,
        report_parser: IReportParser,
        jira_gateway: Optional[IJiraGateway] = None,
        llm_gateway: Optional[ILLMGateway] = None,
    ) -> None:
        """Initialize the container with concrete implementations."""
        self._team_repository = team_repository
        self._report_repository = report_repository
        self._invite_repository = invite_repository
        self._report_parser = report_parser
        self._jira_gateway = jira_gateway
        self._llm_gateway = llm_gateway
    
    # ========================================================================
    # Repository Properties
    # ========================================================================
    @property
    def team_repository(self) -> ITeamRepository:
        if self._team_repository is None:
            raise RuntimeError("Container not initialized. Call initialize() first.")
        return self._team_repository
    
    @property
    def report_repository(self) -> IReportRepository:
        if self._report_repository is None:
            raise RuntimeError("Container not initialized. Call initialize() first.")
        return self._report_repository
    
    @property
    def invite_repository(self) -> IInviteRepository:
        if self._invite_repository is None:
            raise RuntimeError("Container not initialized. Call initialize() first.")
        return self._invite_repository
    
    # ========================================================================
    # Gateway Properties
    # ========================================================================
    @property
    def jira_gateway(self) -> Optional[IJiraGateway]:
        return self._jira_gateway if self.config.jira_enabled else None
    
    @property
    def llm_gateway(self) -> Optional[ILLMGateway]:
        return self._llm_gateway if self.config.llm_enabled else None
    
    # ========================================================================
    # Use Case Properties (Lazy Initialization)
    # ========================================================================
    @property
    def submit_report_use_case(self) -> SubmitDailyReportUseCase:
        """Get SubmitDailyReportUseCase with all dependencies injected."""
        if self._submit_report_use_case is None:
            self._submit_report_use_case = SubmitDailyReportUseCase(
                team_repository=self.team_repository,
                report_repository=self.report_repository,
                parser=self._report_parser,
                jira_gateway=self.jira_gateway,
            )
        return self._submit_report_use_case
    
    @property
    def match_tasks_use_case(self) -> Optional[MatchTasksToJiraUseCase]:
        """Get MatchTasksToJiraUseCase if Jira is enabled."""
        if not self.config.jira_enabled or not self._jira_gateway:
            return None
        
        if self._match_tasks_use_case is None:
            self._match_tasks_use_case = MatchTasksToJiraUseCase(
                jira_gateway=self._jira_gateway,
                llm_gateway=self.llm_gateway,
            )
        return self._match_tasks_use_case
    
    @property
    def manage_members_use_case(self) -> ManageTeamMembersUseCase:
        """Get ManageTeamMembersUseCase with dependencies injected."""
        if self._manage_members_use_case is None:
            self._manage_members_use_case = ManageTeamMembersUseCase(
                team_repository=self.team_repository,
            )
        return self._manage_members_use_case
    
    @property
    def create_invite_use_case(self) -> CreateInviteUseCase:
        """Get CreateInviteUseCase with dependencies injected."""
        if self._create_invite_use_case is None:
            self._create_invite_use_case = CreateInviteUseCase(
                team_repository=self.team_repository,
                invite_repository=self.invite_repository,
                bot_username=self.config.bot_username,
            )
        return self._create_invite_use_case
    
    # ========================================================================
    # Factory Methods for Testing
    # ========================================================================
    @classmethod
    def create_for_testing(
        cls,
        team_repository: ITeamRepository,
        report_repository: IReportRepository,
        invite_repository: IInviteRepository,
        report_parser: IReportParser,
    ) -> "Container":
        """Create a container for testing with in-memory repositories."""
        config = ContainerConfig(jira_enabled=False, llm_enabled=False)
        container = cls(config)
        container.initialize(
            team_repository=team_repository,
            report_repository=report_repository,
            invite_repository=invite_repository,
            report_parser=report_parser,
        )
        return container


__all__ = ["Container", "ContainerConfig"]
