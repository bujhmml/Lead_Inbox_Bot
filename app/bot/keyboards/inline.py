from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.bot.callbacks import (
    CreateLeadConfirmCallback,
    LeadActionCallback,
    LeadAssignCallback,
    LeadBackCallback,
    LeadOpenCallback,
    LeadStatusCallback,
    ManagerActionCallback,
)
from app.models import Lead, LeadStatus, User
from app.services.users import ManagerLoad


def lead_list_keyboard(leads: list[Lead], section: str) -> InlineKeyboardMarkup | None:
    if not leads:
        return None

    builder = InlineKeyboardBuilder()
    for lead in leads:
        builder.button(
            text=f"#{lead.id} {lead.name} | {lead.status.label}",
            callback_data=LeadOpenCallback(lead_id=lead.id, section=section).pack(),
        )
    builder.adjust(1)
    return builder.as_markup()


def lead_actions_keyboard(lead_id: int, section: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(
            text="Взять в работу",
            callback_data=LeadActionCallback(action="take", lead_id=lead_id, section=section).pack(),
        ),
        InlineKeyboardButton(
            text="Назначить менеджера",
            callback_data=LeadActionCallback(action="assign", lead_id=lead_id, section=section).pack(),
        ),
    )
    builder.row(
        InlineKeyboardButton(
            text="Сменить статус",
            callback_data=LeadActionCallback(action="status_menu", lead_id=lead_id, section=section).pack(),
        ),
        InlineKeyboardButton(
            text="Добавить заметку",
            callback_data=LeadActionCallback(action="note", lead_id=lead_id, section=section).pack(),
        ),
    )
    builder.row(
        InlineKeyboardButton(
            text="Показать карточку",
            callback_data=LeadActionCallback(action="refresh", lead_id=lead_id, section=section).pack(),
        ),
    )
    builder.row(
        InlineKeyboardButton(
            text="Закрыть успешно",
            callback_data=LeadActionCallback(action="won", lead_id=lead_id, section=section).pack(),
        ),
        InlineKeyboardButton(
            text="Отметить как потерян",
            callback_data=LeadActionCallback(action="lost", lead_id=lead_id, section=section).pack(),
        ),
    )
    builder.row(
        InlineKeyboardButton(
            text="Назад",
            callback_data=LeadBackCallback(section=section).pack(),
        ),
    )
    return builder.as_markup()


def lead_status_keyboard(lead_id: int, section: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for status in LeadStatus:
        builder.button(
            text=status.label,
            callback_data=LeadStatusCallback(lead_id=lead_id, status=status.value, section=section).pack(),
        )
    builder.button(
        text="Назад",
        callback_data=LeadActionCallback(action="refresh", lead_id=lead_id, section=section).pack(),
    )
    builder.adjust(1)
    return builder.as_markup()


def manager_selection_keyboard(managers: list[User], lead_id: int, section: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for manager in managers:
        builder.button(
            text=manager.full_name,
            callback_data=LeadAssignCallback(lead_id=lead_id, manager_id=manager.id, section=section).pack(),
        )
    builder.button(
        text="Назад",
        callback_data=LeadActionCallback(action="refresh", lead_id=lead_id, section=section).pack(),
    )
    builder.adjust(1)
    return builder.as_markup()


def create_lead_confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Создать лид",
                    callback_data=CreateLeadConfirmCallback(action="confirm").pack(),
                ),
                InlineKeyboardButton(
                    text="Отменить",
                    callback_data=CreateLeadConfirmCallback(action="cancel").pack(),
                ),
            ],
        ],
    )


def managers_keyboard(rows: list[ManagerLoad]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(
        text="Добавить менеджера",
        callback_data=ManagerActionCallback(action="add", manager_id=0).pack(),
    )
    for row in rows:
        builder.button(
            text=f"Удалить: {row.manager.full_name}",
            callback_data=ManagerActionCallback(action="remove", manager_id=row.manager.id).pack(),
        )
    builder.adjust(1)
    return builder.as_markup()
