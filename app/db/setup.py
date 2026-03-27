from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.config import Settings
from app.db.base import Base
from app.services.leads import LeadService
from app.services.users import UserService


async def initialize_database(
    engine: AsyncEngine,
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
) -> None:
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async with session_factory() as session:
        user_service = UserService(session)
        await user_service.ensure_admin_placeholders(settings.admin_ids)

        if settings.seed_demo_data:
            lead_service = LeadService(session, settings)
            await lead_service.seed_demo_data()
