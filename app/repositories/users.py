from __future__ import annotations

from sqlalchemy import Select, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Lead, LeadStatus, Role, User


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, user_id: int) -> User | None:
        return await self.session.get(User, user_id)

    async def get_by_telegram_id(self, telegram_id: int) -> User | None:
        stmt = select(User).where(User.telegram_id == telegram_id)
        return await self.session.scalar(stmt)

    async def list_managers(self, active_only: bool = True) -> list[User]:
        stmt = select(User).where(User.role == Role.MANAGER)
        if active_only:
            stmt = stmt.where(User.is_active.is_(True))
        stmt = stmt.order_by(User.full_name.asc(), User.id.asc())
        return list(await self.session.scalars(stmt))

    async def list_admins(self) -> list[User]:
        stmt = select(User).where(User.role == Role.ADMIN, User.is_active.is_(True)).order_by(User.id.asc())
        return list(await self.session.scalars(stmt))

    async def list_managers_with_load(self) -> list[tuple[User, int, int]]:
        active_filter = Lead.status.in_([LeadStatus.NEW, LeadStatus.IN_PROGRESS, LeadStatus.WAITING])
        stmt: Select[tuple[User, int, int]] = (
            select(
                User,
                func.count(Lead.id).label("total_leads"),
                func.coalesce(func.sum(case((active_filter, 1), else_=0)), 0).label("active_leads"),
            )
            .where(User.role == Role.MANAGER, User.is_active.is_(True))
            .outerjoin(Lead, Lead.responsible_manager_id == User.id)
            .group_by(User.id)
            .order_by(User.full_name.asc(), User.id.asc())
        )

        rows = await self.session.execute(stmt)
        result: list[tuple[User, int, int]] = []
        for manager, total_leads, active_leads in rows.all():
            result.append((manager, total_leads or 0, active_leads or 0))
        return result

    async def save(self, user: User) -> User:
        self.session.add(user)
        await self.session.flush()
        return user
