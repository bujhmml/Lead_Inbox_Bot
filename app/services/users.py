from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Lead, LeadStatus, Role, User
from app.repositories import UserRepository
from app.db.base import utcnow
from app.utils.datetime import normalize_datetime
from app.utils.validation import parse_telegram_id


@dataclass(slots=True)
class ManagerLoad:
    manager: User
    total_leads: int
    active_leads: int


class UserService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = UserRepository(session)

    async def sync_telegram_user(
        self,
        telegram_id: int,
        full_name: str,
        username: str | None,
        admin_ids: tuple[int, ...],
    ) -> User | None:
        user = await self.users.get_by_telegram_id(telegram_id)
        if user is None and telegram_id not in admin_ids:
            return None

        if user is None:
            user = User(
                telegram_id=telegram_id,
                full_name=full_name,
                username=username,
                role=Role.ADMIN,
                is_active=True,
            )
        else:
            user.full_name = full_name
            user.username = username
            user.is_active = True
            if telegram_id in admin_ids:
                user.role = Role.ADMIN

        await self.users.save(user)
        await self.session.commit()
        await self.session.refresh(user)
        return user

    async def ensure_admin_placeholders(self, admin_ids: tuple[int, ...]) -> None:
        changed = False
        for admin_id in admin_ids:
            existing = await self.users.get_by_telegram_id(admin_id)
            if existing is None:
                user = User(
                    telegram_id=admin_id,
                    full_name=f"Администратор {admin_id}",
                    username=None,
                    role=Role.ADMIN,
                    is_active=True,
                )
                await self.users.save(user)
                changed = True
            else:
                if existing.role != Role.ADMIN or not existing.is_active:
                    existing.role = Role.ADMIN
                    existing.is_active = True
                    await self.users.save(existing)
                    changed = True

        if changed:
            await self.session.commit()

    async def list_managers_with_load(self) -> list[ManagerLoad]:
        rows = await self.users.list_managers_with_load()
        return [ManagerLoad(manager=row[0], total_leads=row[1], active_leads=row[2]) for row in rows]

    async def add_manager(self, telegram_id: int, full_name: str, username: str | None = None) -> User:
        telegram_id = parse_telegram_id(str(telegram_id))
        existing = await self.users.get_by_telegram_id(telegram_id)

        if existing and existing.role == Role.ADMIN:
            raise ValueError("Пользователь уже является администратором.")

        if existing is None:
            manager = User(
                telegram_id=telegram_id,
                full_name=full_name,
                username=username,
                role=Role.MANAGER,
                is_active=True,
            )
        else:
            manager = existing
            manager.role = Role.MANAGER
            manager.full_name = full_name
            manager.username = username or manager.username
            manager.is_active = True

        await self.users.save(manager)
        await self.session.commit()
        await self.session.refresh(manager)
        return manager

    async def remove_manager(self, manager_id: int) -> User:
        manager = await self.users.get_by_id(manager_id)
        if manager is None or manager.role != Role.MANAGER or not manager.is_active:
            raise ValueError("Менеджер не найден.")

        stmt = select(Lead).where(
            Lead.responsible_manager_id == manager.id,
            Lead.status.in_([LeadStatus.NEW, LeadStatus.IN_PROGRESS, LeadStatus.WAITING]),
        )
        leads = list(await self.session.scalars(stmt))
        now = utcnow()
        for lead in leads:
            lead.responsible_manager_id = None
            lead.status = LeadStatus.NEW
            lead.status_changed_at = now
            lead.is_overdue = normalize_datetime(lead.first_response_deadline) < now

        manager.is_active = False
        await self.users.save(manager)
        await self.session.commit()
        await self.session.refresh(manager)
        return manager
