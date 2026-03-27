from __future__ import annotations

import logging

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError

from app.bot.keyboards.inline import lead_actions_keyboard
from app.config import Settings
from app.models import Lead, User
from app.utils.formatting import format_lead_card


logger = logging.getLogger(__name__)


class NotificationService:
    def __init__(self, bot: Bot, settings: Settings) -> None:
        self.bot = bot
        self.settings = settings

    async def send_new_lead_notifications(self, recipients: list[User], lead: Lead) -> None:
        if not recipients:
            return
        text = "Появился новый лид.\n\n" + format_lead_card(lead, self.settings)
        keyboard = lead_actions_keyboard(lead.id, section="new")
        await self._broadcast(recipients, text, keyboard)

    async def send_assignment_notifications(self, recipients: list[User], lead: Lead) -> None:
        if not recipients:
            return
        text = "Обновление по лиду.\n\n" + format_lead_card(lead, self.settings)
        keyboard = lead_actions_keyboard(lead.id, section="my")
        await self._broadcast(recipients, text, keyboard)

    async def _broadcast(self, recipients: list[User], text: str, keyboard) -> None:
        for recipient in recipients:
            try:
                await self.bot.send_message(
                    chat_id=recipient.telegram_id,
                    text=text,
                    reply_markup=keyboard,
                )
            except (TelegramForbiddenError, TelegramBadRequest):
                logger.info("Не удалось отправить уведомление пользователю %s", recipient.telegram_id)
