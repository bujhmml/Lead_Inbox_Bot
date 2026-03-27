from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards.reply import BTN_STATS
from app.config import Settings
from app.models import Role, User
from app.services.leads import LeadService
from app.services.users import UserService
from app.utils.formatting import format_stats_text


router = Router()


def _has_access(user: User | None) -> bool:
    return user is not None and user.is_active


@router.message(Command("stats"))
@router.message(F.text == BTN_STATS)
async def show_stats(
    message: Message,
    current_user: User | None,
    session: AsyncSession,
    settings: Settings,
) -> None:
    if not _has_access(current_user):
        await message.answer("Доступ к статистике пока не выдан.")
        return

    lead_service = LeadService(session, settings)
    stats = await lead_service.stats_for_user(current_user)
    manager_rows = []
    if current_user.role == Role.ADMIN:
        manager_rows = await UserService(session).list_managers_with_load()

    await message.answer(format_stats_text(stats, current_user.role, manager_rows))
