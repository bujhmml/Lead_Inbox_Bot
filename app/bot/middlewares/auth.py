from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.services.users import UserService


class AuthMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[Any, dict[str, Any]], Awaitable[Any]],
        event: Any,
        data: dict[str, Any],
    ) -> Any:
        session: AsyncSession = data["session"]
        settings: Settings = data["settings"]
        current_user = None

        from_user = getattr(event, "from_user", None)
        if from_user is not None:
            current_user = await UserService(session).sync_telegram_user(
                telegram_id=from_user.id,
                full_name=from_user.full_name,
                username=from_user.username,
                admin_ids=settings.admin_ids,
            )

        data["current_user"] = current_user
        return await handler(event, data)
