from __future__ import annotations

import logging

from aiogram import Router
from aiogram.types import ErrorEvent


router = Router()
logger = logging.getLogger(__name__)


@router.error()
async def handle_error(event: ErrorEvent) -> bool:
    logger.exception("Unhandled bot error", exc_info=event.exception)

    if event.update.callback_query:
        callback = event.update.callback_query
        try:
            await callback.answer("Произошла ошибка. Попробуйте ещё раз.", show_alert=True)
            if callback.message:
                await callback.message.answer("Что-то пошло не так. Попробуйте ещё раз позже.")
        except Exception:
            logger.exception("Failed to report callback error")
        return True

    if event.update.message:
        try:
            await event.update.message.answer("Что-то пошло не так. Попробуйте ещё раз позже.")
        except Exception:
            logger.exception("Failed to report message error")
        return True

    return True
