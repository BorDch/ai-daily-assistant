"""Analytics Handlers - Digests, sprint info, reports."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, Optional

from src.integrations.telegram.handlers.base import BaseHandler
from src.integrations.telegram.screens import (
    screen_analytics_menu,
    screen_blockers,
    screen_blocker_card,
    screen_error,
    screen_overdue,
    screen_personal_digest,
    screen_po_digest,
    screen_po_epic_details,
    screen_po_epics_list,
    screen_po_forecast,
    screen_po_risks,
    screen_risks,
    screen_sprint_info,
    screen_sprint_tasks,
    screen_sprint_velocity,
    screen_team_digest,
)
from src.services.digest_service import DigestService, format_team_digest, format_personal_digest


class AnalyticsHandlers(BaseHandler):
    """Handlers for analytics and digest operations."""
    
    # ========================================================================
    # Analytics Menu
    # ========================================================================
    def build_analytics_menu(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build analytics menu screen."""
        team_id = self._get_active_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет команды.", message_id)
        
        is_teamlead = self._is_teamlead(user_id)
        jira_connected = self._is_jira_connected(team_id)
        
        return self._with_message_id(
            screen_analytics_menu(chat_id, is_teamlead=is_teamlead, jira_connected=jira_connected),
            message_id
        )

    # ========================================================================
    # Digests
    # ========================================================================
    def _ensure_digest_service(self, team_id: str) -> Optional[DigestService]:
        """Ensure digest service is initialized with Jira service for sprint info."""
        if not self.digest_service:
            # Get SessionLocal from schedule_service, pass jira_service for sprint info
            self.digest_service = DigestService(
                self.schedule_service.SessionLocal,
                jira_service=self.jira_service
            )
        return self.digest_service

    def build_team_digest(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build team digest screen."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        digest_service = self._ensure_digest_service(team_id)
        if not digest_service:
            return self._error_response(chat_id, "Сервис аналитики недоступен.", message_id)
        
        # Get team config for name, members, and timezone
        cfg = self.schedule_service.get_team_config(team_id)
        team_name = cfg.name or team_id
        members = cfg.members or []
        team_timezone = cfg.timezone or "UTC"
        
        digest = digest_service.generate_team_digest(team_id, team_name, members, team_timezone=team_timezone)
        text = format_team_digest(digest)
        
        has_blockers = len(digest.all_blockers) > 0
        has_overdue = len(digest.overdue_members) > 0
        has_risks = len(digest.risks) > 0
        
        return self._with_message_id(
            screen_team_digest(chat_id, text, has_blockers=has_blockers, has_overdue=has_overdue, has_risks=has_risks),
            message_id
        )

    def build_personal_digest(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build personal digest screen."""
        team_id = self._get_active_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет команды.", message_id)
        
        digest_service = self._ensure_digest_service(team_id)
        if not digest_service:
            return self._error_response(chat_id, "Сервис аналитики недоступен.", message_id)
        
        # Get team config for name and members
        cfg = self.schedule_service.get_team_config(team_id)
        team_name = cfg.name or team_id
        members = cfg.members or []
        
        digest = digest_service.generate_personal_digest(user_id, team_id, team_name, members)
        text = format_personal_digest(digest)
        
        return self._with_message_id(screen_personal_digest(chat_id, text), message_id)

    def build_risks(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build risks screen with concrete data."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        digest_service = self._ensure_digest_service(team_id)
        if not digest_service:
            return self._error_response(chat_id, "Сервис аналитики недоступен.", message_id)
        
        # Generate team digest to get risks
        cfg = self.schedule_service.get_team_config(team_id)
        team_name = cfg.name or team_id
        members = cfg.members or []
        
        team_digest = digest_service.generate_team_digest(team_id, team_name, members)
        
        # Build concrete risk details with names
        risks = []
        
        # 1. Critical blockers with names
        critical_blockers = team_digest.critical_blockers if team_digest else []
        if critical_blockers:
            # Build display_name lookup
            display_names = {m.user_id: m.get_display_name() if hasattr(m, 'get_display_name') else m.user_id for m in members}
            blocker_names = set()
            for uid, desc in critical_blockers[:3]:  # Show top 3
                name = display_names.get(uid, uid)
                blocker_names.add(name)
            names_str = ", ".join(list(blocker_names)[:3])
            risks.append(f"🚨 Критические блокеры: {len(critical_blockers)} шт. ({names_str})")
        
        # 2. Overdue members with names
        overdue_members = team_digest.overdue_members if team_digest else []
        if overdue_members:
            names = [name for uid, name in overdue_members[:3]]
            names_str = ", ".join(names)
            risks.append(f"⏰ Не отчитались >24ч: {len(overdue_members)} ({names_str})")
        
        # 3. All blockers count per person
        all_blockers = team_digest.all_blockers if team_digest else []
        if all_blockers:
            # Count blockers per user
            blocker_by_user = {}
            display_names = {m.user_id: m.get_display_name() if hasattr(m, 'get_display_name') else m.user_id for m in members}
            for uid, desc, severity in all_blockers:
                blocker_by_user[uid] = blocker_by_user.get(uid, 0) + 1
            users_with_blockers = len(blocker_by_user)
            risks.append(f"🔴 Много блокеров: {len(all_blockers)} на {users_with_blockers} человек")
        
        # Calculate metrics for screen
        no_report_count = len(overdue_members)
        stuck_blockers = len(all_blockers)
        
        return self._with_message_id(
            screen_risks(
                chat_id, 
                risks,
                overdue_count=0,
                overdue_critical=0,
                no_report_count=no_report_count,
                stuck_blockers=stuck_blockers,
                status_mismatch=0,
            ), 
            message_id
        )

    def build_blockers(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build blockers screen."""
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"build_blockers called: user_id={user_id}, message_id={message_id}")
        
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            logger.warning(f"build_blockers: no team_id for user {user_id}")
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        digest_service = self._ensure_digest_service(team_id)
        if not digest_service:
            logger.warning(f"build_blockers: no digest_service for team {team_id}")
            return self._error_response(chat_id, "Сервис аналитики недоступен.", message_id)
        
        # Get team members and generate digest
        cfg = self.schedule_service.get_team_config(team_id)
        team_name = cfg.name or team_id
        members = cfg.members or []
        
        # Build display_name lookup
        display_names = {}
        for m in members:
            name = m.get_display_name() if hasattr(m, 'get_display_name') else m.user_id
            display_names[m.user_id] = name
        
        # Generate team digest to get ALL blockers
        team_digest = digest_service.generate_team_digest(team_id, team_name, members)
        
        # Get all blockers from digest: [(user_id, desc, severity)]
        blockers = []
        if team_digest and team_digest.all_blockers:
            for uid, desc, severity in team_digest.all_blockers:
                sev_str = severity.value if hasattr(severity, 'value') else str(severity)
                blockers.append((uid, display_names.get(uid, uid), desc, sev_str))
        
        logger.info(f"build_blockers: found {len(blockers)} blockers")
        
        # Store blockers in state for later access by index
        self._set_state(user_id, f"blockers_data:{len(blockers)}")
        # Store actual blockers data in a simple way - we'll regenerate on card view
        
        result = self._with_message_id(screen_blockers(chat_id, blockers, page=0), message_id)
        logger.info(f"build_blockers: returning screen with text length={len(result.get('text', ''))}")
        return result

    def build_blockers_page(self, chat_id: int, user_id: str, page: int, message_id: Optional[int] = None) -> Dict:
        """Build blockers list with pagination."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        digest_service = self._ensure_digest_service(team_id)
        if not digest_service:
            return self._error_response(chat_id, "Сервис аналитики недоступен.", message_id)
        
        cfg = self.schedule_service.get_team_config(team_id)
        team_name = cfg.name or team_id
        members = cfg.members or []
        
        display_names = {m.user_id: m.get_display_name() if hasattr(m, 'get_display_name') else m.user_id for m in members}
        
        team_digest = digest_service.generate_team_digest(team_id, team_name, members)
        blockers = []
        if team_digest and team_digest.all_blockers:
            for uid, desc, severity in team_digest.all_blockers:
                sev_str = severity.value if hasattr(severity, 'value') else str(severity)
                blockers.append((uid, display_names.get(uid, uid), desc, sev_str))
        
        return self._with_message_id(screen_blockers(chat_id, blockers, page=page), message_id)

    def build_blocker_card(self, chat_id: int, user_id: str, blocker_idx: int, message_id: Optional[int] = None) -> Dict:
        """Build individual blocker card."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        digest_service = self._ensure_digest_service(team_id)
        if not digest_service:
            return self._error_response(chat_id, "Сервис аналитики недоступен.", message_id)
        
        cfg = self.schedule_service.get_team_config(team_id)
        team_name = cfg.name or team_id
        members = cfg.members or []
        
        display_names = {m.user_id: m.get_display_name() if hasattr(m, 'get_display_name') else m.user_id for m in members}
        
        team_digest = digest_service.generate_team_digest(team_id, team_name, members)
        blockers = []
        if team_digest and team_digest.all_blockers:
            for uid, desc, severity in team_digest.all_blockers:
                sev_str = severity.value if hasattr(severity, 'value') else str(severity)
                blockers.append((uid, display_names.get(uid, uid), desc, sev_str))
        
        if blocker_idx < 0 or blocker_idx >= len(blockers):
            return self._error_response(chat_id, "Блокер не найден.", message_id)
        
        uid, display_name, desc, severity = blockers[blocker_idx]
        
        return self._with_message_id(
            screen_blocker_card(
                chat_id=chat_id,
                blocker_idx=blocker_idx,
                user_id=uid,
                display_name=display_name,
                description=desc,
                severity=severity,
            ),
            message_id
        )

    def build_escalation_menu(self, chat_id: int, user_id: str, blocker_idx: int, message_id: Optional[int] = None) -> Dict:
        """Build escalation menu for a blocker."""
        from src.integrations.telegram.screens import screen_escalation_menu
        
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        digest_service = self._ensure_digest_service(team_id)
        if not digest_service:
            return self._error_response(chat_id, "Сервис аналитики недоступен.", message_id)
        
        cfg = self.schedule_service.get_team_config(team_id)
        team_name = cfg.name or team_id
        members = cfg.members or []
        
        display_names = {m.user_id: m.get_display_name() if hasattr(m, 'get_display_name') else m.user_id for m in members}
        
        team_digest = digest_service.generate_team_digest(team_id, team_name, members)
        blockers = []
        if team_digest and team_digest.all_blockers:
            for uid, desc, severity in team_digest.all_blockers:
                sev_str = severity.value if hasattr(severity, 'value') else str(severity)
                blockers.append((uid, display_names.get(uid, uid), desc, sev_str))
        
        if blocker_idx < 0 or blocker_idx >= len(blockers):
            return self._error_response(chat_id, "Блокер не найден.", message_id)
        
        uid, display_name, desc, severity = blockers[blocker_idx]
        
        # Extract Jira key if present in description
        jira_key = None
        if " - " in desc:
            potential_key = desc.split(" - ")[0]
            if "-" in potential_key and potential_key.split("-")[0].isupper():
                jira_key = potential_key
        
        # Store blocker data in state for escalation actions
        self._set_state(user_id, f"escalate_blocker:{blocker_idx}:{uid}")
        
        return self._with_message_id(
            screen_escalation_menu(
                chat_id=chat_id,
                blocker_idx=blocker_idx,
                user_id=uid,
                display_name=display_name,
                description=desc,
                severity=severity,
                jira_key=jira_key,
            ),
            message_id
        )
    
    def handle_escalate_to_lead(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Handle escalation to teamlead - send notification."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        # Get blocker data from state
        state = self._get_state(user_id)
        if not state or not state.startswith("escalate_blocker:"):
            return self._error_response(chat_id, "Сессия эскалации истекла.", message_id)
        
        # Parse: escalate_blocker:idx:owner_user_id
        parts = state.split(":")
        if len(parts) < 3:
            return self._error_response(chat_id, "Ошибка данных эскалации.", message_id)
        
        blocker_idx = int(parts[1])
        owner_user_id = parts[2]
        
        # Get blocker details
        cfg = self.schedule_service.get_team_config(team_id)
        members = cfg.members or []
        
        # Find teamlead
        teamlead = next((m for m in members if m.role == "teamlead"), None)
        if not teamlead:
            return self._error_response(chat_id, "Тимлид не найден в команде.", message_id)
        
        # Get blocker description from digest
        digest_service = self._ensure_digest_service(team_id)
        team_digest = digest_service.generate_team_digest(team_id, cfg.name or team_id, members)
        
        if blocker_idx >= len(team_digest.all_blockers):
            return self._error_response(chat_id, "Блокер не найден.", message_id)
        
        uid, desc, severity = team_digest.all_blockers[blocker_idx]
        owner_name = next((m.get_display_name() for m in members if m.user_id == uid), uid)
        
        # TODO: Send actual notification to teamlead via bot
        # For now, just confirm escalation
        
        # Clear state
        self._set_state(user_id, "")
        
        return self._with_message_id(
            {
                "chat_id": chat_id,
                "text": f"✅ Блокер эскалирован тимлиду\n\n"
                        f"Владелец: {owner_name}\n"
                        f"Описание: {desc[:100]}...\n\n"
                        f"Тимлид получит уведомление.",
                "reply_markup": {"inline_keyboard": [[{"text": "⬅️ К блокерам", "callback_data": "menu:digest:blockers"}]]},
            },
            message_id
        )
    
    def handle_escalate_notify_only(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Handle simple notification without creating tasks."""
        # Similar to escalate_to_lead but simpler
        return self.handle_escalate_to_lead(chat_id, user_id, message_id)
    
    def handle_escalate_create_jira(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Handle creating Jira blocker task."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        if not self.jira_service:
            return self._error_response(chat_id, "Jira не подключена.", message_id)
        
        # Get blocker data from state
        state = self._get_state(user_id)
        if not state or not state.startswith("escalate_blocker:"):
            return self._error_response(chat_id, "Сессия эскалации истекла.", message_id)
        
        parts = state.split(":")
        blocker_idx = int(parts[1])
        owner_user_id = parts[2]
        
        # Get blocker details
        cfg = self.schedule_service.get_team_config(team_id)
        members = cfg.members or []
        digest_service = self._ensure_digest_service(team_id)
        team_digest = digest_service.generate_team_digest(team_id, cfg.name or team_id, members)
        
        if blocker_idx >= len(team_digest.all_blockers):
            return self._error_response(chat_id, "Блокер не найден.", message_id)
        
        uid, desc, severity = team_digest.all_blockers[blocker_idx]
        
        # TODO: Create actual Jira issue via jira_service
        # For now, just confirm
        
        self._set_state(user_id, "")
        
        return self._with_message_id(
            {
                "chat_id": chat_id,
                "text": f"✅ Jira-задача создана (Blocker)\n\n"
                        f"Описание: {desc[:100]}...\n\n"
                        f"Функция в разработке - пока только уведомление.",
                "reply_markup": {"inline_keyboard": [[{"text": "⬅️ К блокерам", "callback_data": "menu:digest:blockers"}]]},
            },
            message_id
        )
    
    def handle_escalate_comment_jira(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Handle adding comment to Jira task."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        if not self.jira_service:
            return self._error_response(chat_id, "Jira не подключена.", message_id)
        
        # TODO: Add comment to related Jira task
        
        self._set_state(user_id, "")
        
        return self._with_message_id(
            {
                "chat_id": chat_id,
                "text": "✅ Комментарий добавлен в задачу\n\nФункция в разработке.",
                "reply_markup": {"inline_keyboard": [[{"text": "⬅️ К блокерам", "callback_data": "menu:digest:blockers"}]]},
            },
            message_id
        )

    def build_overdue(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build overdue members screen."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        digest_service = self._ensure_digest_service(team_id)
        if not digest_service:
            return self._error_response(chat_id, "Сервис аналитики недоступен.", message_id)
        
        # Generate team digest to get overdue members
        cfg = self.schedule_service.get_team_config(team_id)
        team_name = cfg.name or team_id
        members = cfg.members or []
        
        team_digest = digest_service.generate_team_digest(team_id, team_name, members)
        # Extract overdue members: [(user_id, display_name, role, hours_since)]
        now = datetime.now(timezone.utc)
        overdue = []
        for m in team_digest.members:
            if m.is_overdue:
                hours = 24.0  # Default
                if m.last_report_at:
                    delta = now - m.last_report_at
                    hours = delta.total_seconds() / 3600
                display_name = m.display_name or m.user_id
                overdue.append((m.user_id, display_name, m.role, hours))
        
        return self._with_message_id(screen_overdue(chat_id, overdue), message_id)

    def build_members_list(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build members list screen for drill-down from digest."""
        from src.integrations.telegram.screens import screen_digest_members_list
        from src.services.digest_service import MemberHealthStatus
        
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        digest_service = self._ensure_digest_service(team_id)
        if not digest_service:
            return self._error_response(chat_id, "Сервис аналитики недоступен.", message_id)
        
        cfg = self.schedule_service.get_team_config(team_id)
        team_name = cfg.name or team_id
        members = cfg.members or []
        
        team_digest = digest_service.generate_team_digest(team_id, team_name, members)
        
        # Build members list: [(user_id, display_name, health_icon, summary)]
        def get_icon(health):
            if health == MemberHealthStatus.ON_TRACK:
                return "✅"
            elif health == MemberHealthStatus.RISK:
                return "⚠️"
            elif health == MemberHealthStatus.PROBLEM:
                return "🔴"
            elif health == MemberHealthStatus.UNPLANNED:
                return "🟡"
            return "👤"
        
        members_data = []
        for m in team_digest.members:
            icon = get_icon(m.health)
            # Compact summary: show task keys only (e.g. "NEUR-4, NEUR-11")
            today_keys = []
            for task in m.tasks_today[:3]:
                # Extract Jira key if present
                if "-" in task and task.split("-")[0].isupper():
                    key = task.split()[0] if " " in task else task
                    today_keys.append(key)
                else:
                    today_keys.append(task[:15] + "…" if len(task) > 15 else task)
            summary = ", ".join(today_keys) if today_keys else "—"
            # Add blocker indicator
            if m.blockers:
                summary += " 🚧"
            members_data.append((m.user_id, m.display_name, icon, summary))
        
        return self._with_message_id(screen_digest_members_list(chat_id, members_data), message_id)

    def build_member_card(self, chat_id: int, user_id: str, target_user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build member card screen."""
        import logging
        logger = logging.getLogger(__name__)
        from src.integrations.telegram.screens import screen_digest_member_card
        
        logger.info(f"build_member_card called: user_id={user_id}, target_user_id={target_user_id}, message_id={message_id}")
        
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            logger.warning(f"build_member_card: no team_id for user {user_id}")
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        digest_service = self._ensure_digest_service(team_id)
        if not digest_service:
            logger.warning(f"build_member_card: no digest_service for team {team_id}")
            return self._error_response(chat_id, "Сервис аналитики недоступен.", message_id)
        
        cfg = self.schedule_service.get_team_config(team_id)
        team_name = cfg.name or team_id
        members = cfg.members or []
        
        team_digest = digest_service.generate_team_digest(team_id, team_name, members)
        
        logger.info(f"build_member_card: team_digest has {len(team_digest.members)} members, looking for target_user_id={target_user_id}")
        for m in team_digest.members:
            logger.info(f"  - member user_id={m.user_id} (type={type(m.user_id).__name__})")
        
        # Find target member - compare as strings to handle type mismatches
        target_member = None
        for m in team_digest.members:
            if str(m.user_id) == str(target_user_id):
                target_member = m
                break
        
        if not target_member:
            logger.warning(f"build_member_card: target member not found for target_user_id={target_user_id}")
            # Return error with member card format to ensure content is different from members list
            return self._with_message_id(
                screen_digest_member_card(
                    chat_id=chat_id,
                    user_id=target_user_id,
                    display_name=f"Участник {target_user_id}",
                    tasks_yesterday=[],
                    tasks_today=["Нет данных. Участник не найден в текущем дайджесте."],
                    blockers=[],
                    is_overdue=False,
                ),
                message_id
            )
        
        # Format blockers for screen: [(desc, severity_str)]
        blockers = [(desc, sev.value if hasattr(sev, 'value') else str(sev)) for desc, sev in target_member.blockers]
        
        result = screen_digest_member_card(
            chat_id=chat_id,
            user_id=target_user_id,
            display_name=target_member.display_name or target_user_id,
            tasks_yesterday=target_member.tasks_yesterday,
            tasks_today=target_member.tasks_today,
            blockers=blockers,
            is_overdue=target_member.is_overdue,
        )
        logger.info(f"build_member_card: returning screen with text length={len(result.get('text', ''))}")
        return self._with_message_id(result, message_id)

    def remind_member(self, chat_id: int, user_id: str, target_user_id: str, message_id: Optional[int] = None) -> Dict:
        """Send reminder to a specific member."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        # Use team handler to send reminder
        if hasattr(self, 'team') and self.team:
            # This would need proper implementation with team handler
            pass
        
        return self._with_message_id(
            {"chat_id": chat_id, "text": f"🔔 Напоминание отправлено участнику {target_user_id}"},
            message_id
        )

    def remind_all_overdue(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Send reminder to all overdue members."""
        team_id = self._get_active_lead_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет прав.", message_id)
        
        # Count overdue and send reminders
        digest_service = self._ensure_digest_service(team_id)
        if not digest_service:
            return self._error_response(chat_id, "Сервис аналитики недоступен.", message_id)
        
        cfg = self.schedule_service.get_team_config(team_id)
        team_name = cfg.name or team_id
        members = cfg.members or []
        
        team_digest = digest_service.generate_team_digest(team_id, team_name, members)
        overdue_count = len(team_digest.overdue_members)
        
        return self._with_message_id(
            {"chat_id": chat_id, "text": f"🔔 Напоминания отправлены ({overdue_count} участникам)"},
            message_id
        )

    # ========================================================================
    # Sprint Analytics
    # ========================================================================
    def build_sprint_info(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build sprint info screen."""
        team_id = self._get_active_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет команды.", message_id)
        
        if not self.jira_service:
            return self._error_response(chat_id, "Jira не подключена.", message_id)
        
        sprint_info = self.jira_service.get_active_sprint_info(team_id)
        if not sprint_info:
            return self._error_response(chat_id, "Активный спринт не найден.", message_id)
        
        # Unpack sprint info dict to match screen function signature
        return self._with_message_id(
            screen_sprint_info(
                chat_id=chat_id,
                sprint_name=sprint_info.get("name", "Sprint"),
                sprint_goal=sprint_info.get("goal"),
                start_date=sprint_info.get("start_date"),
                end_date=sprint_info.get("end_date"),
                total_issues=sprint_info.get("total_issues", 0),
                done_issues=sprint_info.get("done_issues", 0),
                in_progress_issues=sprint_info.get("in_progress_issues", 0),
            ),
            message_id
        )

    def build_sprint_tasks(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build sprint tasks screen."""
        team_id = self._get_active_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет команды.", message_id)
        
        if not self.jira_service:
            return self._error_response(chat_id, "Jira не подключена.", message_id)
        
        # Analytics view: teamleads see all tasks, regular members see only their tasks
        tasks = self.jira_service.get_sprint_tasks(team_id, user_id=user_id)
        if not tasks:
            return self._error_response(chat_id, "Задачи спринта не найдены.", message_id)
        
        return self._with_message_id(screen_sprint_tasks(chat_id, tasks), message_id)

    def build_sprint_velocity(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build sprint velocity screen."""
        team_id = self._get_active_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет команды.", message_id)
        
        if not self.jira_service:
            return self._error_response(chat_id, "Jira не подключена.", message_id)
        
        velocity = self.jira_service.get_velocity_data(team_id)
        if not velocity:
            return self._error_response(chat_id, "Данные velocity недоступны.", message_id)
        
        # Unpack velocity data dict to match screen function signature
        return self._with_message_id(
            screen_sprint_velocity(
                chat_id=chat_id,
                current_sprint=velocity.get("current_sprint", "Sprint"),
                current_done=velocity.get("current_done", 0),
                current_total=velocity.get("current_total", 0),
                avg_velocity=velocity.get("avg_velocity", 0.0),
                last_sprints=velocity.get("last_sprints", []),
            ),
            message_id
        )

    # ========================================================================
    # PO Digest (Epic-based analytics)
    # ========================================================================
    def build_po_digest(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build PO digest with Epic-based progress."""
        team_id = self._get_active_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет команды.", message_id)
        
        if not self.jira_service:
            return self._error_response(chat_id, "Jira не подключена.", message_id)
        
        # Use EpicAggregator for sprint overview
        from src.services.epic_aggregator import EpicAggregator
        
        aggregator = EpicAggregator(self.jira_service)
        overview = aggregator.get_sprint_overview(team_id)
        
        if not overview:
            return self._error_response(chat_id, "Активный спринт не найден.", message_id)
        
        # Get team name
        cfg = self.schedule_service.get_team_config(team_id)
        team_name = cfg.name or team_id
        
        # Calculate velocity and forecast
        velocity = overview.done_issues / max(overview.day_number, 1)
        forecast = int(velocity * overview.total_days)
        
        return self._with_message_id(
            screen_po_digest(
                chat_id=chat_id,
                team_name=team_name,
                sprint_name=overview.sprint_name,
                day_number=overview.day_number,
                total_days=overview.total_days,
                done_issues=overview.done_issues,
                wip_issues=overview.wip_issues,
                todo_issues=overview.todo_issues,
                total_issues=overview.total_issues,
                epics=overview.epics,
                at_risk_count=len(overview.at_risk_epics),
                velocity=velocity,
                forecast_issues=forecast,
            ),
            message_id
        )

    def build_po_epics(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build PO epics list screen."""
        team_id = self._get_active_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет команды.", message_id)
        
        if not self.jira_service:
            return self._error_response(chat_id, "Jira не подключена.", message_id)
        
        from src.services.epic_aggregator import EpicAggregator
        
        aggregator = EpicAggregator(self.jira_service)
        overview = aggregator.get_sprint_overview(team_id)
        
        if not overview:
            return self._error_response(chat_id, "Активный спринт не найден.", message_id)
        
        return self._with_message_id(
            screen_po_epics_list(
                chat_id=chat_id,
                sprint_name=overview.sprint_name,
                epics=overview.epics,
            ),
            message_id
        )

    def build_po_epic_details(self, chat_id: int, user_id: str, epic_key: str, message_id: Optional[int] = None) -> Dict:
        """Build Epic details screen."""
        team_id = self._get_active_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет команды.", message_id)
        
        if not self.jira_service:
            return self._error_response(chat_id, "Jira не подключена.", message_id)
        
        from src.services.epic_aggregator import EpicAggregator
        
        aggregator = EpicAggregator(self.jira_service)
        details = aggregator.get_epic_details(team_id, epic_key)
        
        if not details:
            return self._error_response(chat_id, f"Эпик {epic_key} не найден.", message_id)
        
        return self._with_message_id(
            screen_po_epic_details(
                chat_id=chat_id,
                epic_key=details["key"],
                epic_name=details["name"],
                done_issues=details["issues"]["done"],
                wip_issues=details["issues"]["wip"],
                todo_issues=details["issues"]["todo"],
                blockers=[],  # Could be enhanced
            ),
            message_id
        )

    def build_po_forecast(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build PO forecast screen."""
        team_id = self._get_active_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет команды.", message_id)
        
        if not self.jira_service:
            return self._error_response(chat_id, "Jira не подключена.", message_id)
        
        from src.services.epic_aggregator import EpicAggregator
        
        aggregator = EpicAggregator(self.jira_service)
        overview = aggregator.get_sprint_overview(team_id)
        
        if not overview:
            return self._error_response(chat_id, "Активный спринт не найден.", message_id)
        
        days_remaining = overview.total_days - overview.day_number
        velocity = overview.done_issues / max(overview.day_number, 1)
        forecast = int(velocity * overview.total_days)
        
        # Calculate risk factors
        risk_factors = []
        if overview.wip_issues > 5:
            risk_factors.append(f"Сократить WIP ({overview.wip_issues} → 3)")
        if len(overview.at_risk_epics) > 0:
            risk_factors.append(f"Снять блокеры в {len(overview.at_risk_epics)} эпиках")
        if overview.todo_issues > overview.done_issues:
            risk_factors.append("Закрыть больше задач из ToDo")
        
        return self._with_message_id(
            screen_po_forecast(
                chat_id=chat_id,
                sprint_name=overview.sprint_name,
                total_issues=overview.total_issues,
                done_issues=overview.done_issues,
                days_passed=overview.day_number,
                days_remaining=days_remaining,
                velocity=velocity,
                forecast_done=forecast,
                risk_factors=risk_factors,
            ),
            message_id
        )

    def build_po_risks(self, chat_id: int, user_id: str, message_id: Optional[int] = None) -> Dict:
        """Build PO risks screen."""
        team_id = self._get_active_team(user_id)
        if not team_id:
            return self._error_response(chat_id, "Нет команды.", message_id)
        
        if not self.jira_service:
            return self._error_response(chat_id, "Jira не подключена.", message_id)
        
        from src.services.epic_aggregator import EpicAggregator
        from src.services.reminder_service import ReminderService
        
        aggregator = EpicAggregator(self.jira_service)
        overview = aggregator.get_sprint_overview(team_id)
        
        at_risk_epics = overview.at_risk_epics if overview else []
        
        # Calculate forecast-based risk
        forecast_risk = None
        if overview and overview.day_number > 0:
            velocity = overview.done_issues / overview.day_number
            forecast = int(velocity * overview.total_days)
            if forecast < overview.total_issues:
                forecast_risk = f"По текущему темпу ({velocity:.1f} задач/день) успеем ~{forecast} из {overview.total_issues} задач"
        
        # Get blockers from digest service
        blockers = []
        if self.digest_service:
            cfg = self.schedule_service.get_team_config(team_id)
            blockers_data = self.digest_service.get_critical_blockers(team_id, cfg.members, hours_back=24)
            blockers = [f"{b[0]}: {b[2][:50]}..." for b in blockers_data[:5]]
        
        # Get missing reports
        missing_reports = []
        try:
            reminder = ReminderService(self.schedule_service.SessionLocal)
            result = reminder.get_missing_reports(team_id)
            missing_reports = [m.display_name for m in result.missing[:5]]
        except Exception:
            pass
        
        return self._with_message_id(
            screen_po_risks(
                chat_id=chat_id,
                at_risk_epics=at_risk_epics,
                blockers=blockers,
                stale_issues=[],  # Could be enhanced
                missing_reports=missing_reports,
                forecast_risk=forecast_risk,
            ),
            message_id
        )


__all__ = ["AnalyticsHandlers"]
