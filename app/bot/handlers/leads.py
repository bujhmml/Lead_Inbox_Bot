from __future__ import annotations

from html import escape
from typing import Final

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import (
    CreateLeadConfirmCallback,
    LeadActionCallback,
    LeadAssignCallback,
    LeadBackCallback,
    LeadOpenCallback,
    LeadStatusCallback,
)
from app.bot.keyboards.inline import (
    create_lead_confirm_keyboard,
    lead_actions_keyboard,
    lead_list_keyboard,
    lead_status_keyboard,
    manager_selection_keyboard,
)
from app.bot.keyboards.reply import (
    BTN_CREATE_LEAD,
    BTN_MY_LEADS,
    BTN_NEW_LEADS,
    BTN_OVERDUE,
    BTN_SKIP,
    cancel_keyboard,
    main_menu,
)
from app.bot.states import CreateLeadStates, LeadNoteStates
from app.config import Settings
from app.models import LeadStatus, Role, User
from app.services.leads import LeadPayload, LeadService
from app.services.notifications import NotificationService
from app.services.users import UserService
from app.utils.formatting import format_lead_card, format_lead_list_title


router = Router()

SECTION_NEW: Final[str] = "new"
SECTION_MY: Final[str] = "my"
SECTION_ALL: Final[str] = "all"
SECTION_OVERDUE: Final[str] = "overdue"


def _ensure_access(user: User | None) -> bool:
    return user is not None and user.is_active


async def _render_section(
    target: Message | CallbackQuery,
    current_user: User,
    session: AsyncSession,
    settings: Settings,
    section: str,
) -> None:
    service = LeadService(session, settings)
    title = "Лиды"
    leads = []

    if section == SECTION_NEW:
        title = "Новые лиды"
        leads = await service.list_new_leads(current_user)
    elif section == SECTION_MY:
        title = "Мои лиды"
        leads = await service.list_my_leads(current_user)
    elif section == SECTION_OVERDUE:
        title = "Просроченные лиды"
        leads = await service.list_overdue_leads(current_user)
    elif section == SECTION_ALL:
        title = "Все лиды"
        leads = await service.list_all_leads(current_user)
    else:
        raise ValueError("Неизвестный раздел.")

    text = format_lead_list_title(title, leads)
    keyboard = lead_list_keyboard(leads, section)

    if isinstance(target, CallbackQuery):
        await target.message.edit_text(text, reply_markup=keyboard)
        await target.answer()
    else:
        await target.answer(text, reply_markup=keyboard)


async def _open_lead_card(
    callback: CallbackQuery,
    current_user: User,
    session: AsyncSession,
    settings: Settings,
    lead_id: int,
    section: str,
) -> None:
    service = LeadService(session, settings)
    lead = await service.get_lead_or_raise(lead_id)
    if not service.can_view_lead(current_user, lead):
        await callback.answer("У вас нет доступа к этому лиду.", show_alert=True)
        return

    await callback.message.edit_text(
        format_lead_card(lead, settings),
        reply_markup=lead_actions_keyboard(lead.id, section),
    )
    await callback.answer()


@router.message(Command("newlead"))
@router.message(F.text == BTN_CREATE_LEAD)
async def start_create_lead(
    message: Message,
    state: FSMContext,
    current_user: User | None,
) -> None:
    if not _ensure_access(current_user):
        await message.answer("Доступ к созданию лида пока не выдан.")
        return

    await state.clear()
    await state.set_state(CreateLeadStates.waiting_name)
    await message.answer(
        "Введите имя клиента или компании.",
        reply_markup=cancel_keyboard(),
    )


@router.message(CreateLeadStates.waiting_name)
async def create_lead_name(
    message: Message,
    state: FSMContext,
) -> None:
    from app.utils.validation import clean_text

    try:
        name = clean_text(message.text or "", limit=80)
    except ValueError as exc:
        await message.answer(str(exc))
        return

    await state.update_data(name=name)
    await state.set_state(CreateLeadStates.waiting_phone)
    await message.answer("Введите телефон клиента.", reply_markup=cancel_keyboard())


@router.message(CreateLeadStates.waiting_phone)
async def create_lead_phone(
    message: Message,
    state: FSMContext,
) -> None:
    from app.utils.validation import clean_phone

    try:
        phone = clean_phone(message.text or "")
    except ValueError as exc:
        await message.answer(str(exc))
        return

    await state.update_data(phone=phone)
    await state.set_state(CreateLeadStates.waiting_contact)
    await message.answer(
        "Укажите Telegram username или другой контакт. Если контакта нет, нажмите «Пропустить».",
        reply_markup=cancel_keyboard(with_skip=True),
    )


@router.message(CreateLeadStates.waiting_contact)
async def create_lead_contact(
    message: Message,
    state: FSMContext,
) -> None:
    from app.utils.validation import clean_optional_text

    raw_text = message.text or ""
    contact = None if raw_text == BTN_SKIP else raw_text
    try:
        normalized = clean_optional_text(contact, limit=64)
    except ValueError as exc:
        await message.answer(str(exc))
        return

    await state.update_data(contact=normalized)
    await state.set_state(CreateLeadStates.waiting_source)
    await message.answer("Откуда пришёл лид? Например: Сайт, Instagram, Рекомендация.")


@router.message(CreateLeadStates.waiting_source)
async def create_lead_source(
    message: Message,
    state: FSMContext,
) -> None:
    from app.utils.validation import clean_text

    try:
        source = clean_text(message.text or "", limit=80)
    except ValueError as exc:
        await message.answer(str(exc))
        return

    await state.update_data(source=source)
    await state.set_state(CreateLeadStates.waiting_description)
    await message.answer("Коротко опишите запрос или контекст лида.")


@router.message(CreateLeadStates.waiting_description)
async def create_lead_description(
    message: Message,
    state: FSMContext,
) -> None:
    from app.utils.validation import clean_text

    try:
        description = clean_text(message.text or "", limit=500)
    except ValueError as exc:
        await message.answer(str(exc))
        return

    await state.update_data(description=description)
    await state.set_state(CreateLeadStates.waiting_confirmation)
    data = await state.get_data()
    preview = (
        "<b>Проверьте данные лида</b>\n"
        f"Имя: {escape(data['name'])}\n"
        f"Телефон: {escape(data['phone'])}\n"
        f"Telegram / контакт: {escape(data.get('contact') or 'Не указан')}\n"
        f"Источник: {escape(data['source'])}\n"
        f"Описание: {escape(data['description'])}"
    )
    await message.answer(preview, reply_markup=create_lead_confirm_keyboard())


@router.callback_query(CreateLeadConfirmCallback.filter(F.action == "cancel"))
async def cancel_create_lead(
    callback: CallbackQuery,
    state: FSMContext,
    current_user: User | None,
) -> None:
    await state.clear()
    if current_user:
        await callback.message.edit_text("Создание лида отменено.")
        await callback.message.answer("Вы вернулись в главное меню.", reply_markup=main_menu(current_user.role))
    await callback.answer()


@router.callback_query(CreateLeadConfirmCallback.filter(F.action == "confirm"))
async def confirm_create_lead(
    callback: CallbackQuery,
    state: FSMContext,
    current_user: User | None,
    session: AsyncSession,
    settings: Settings,
    bot: Bot,
) -> None:
    if not _ensure_access(current_user):
        await callback.answer("Нет доступа.", show_alert=True)
        return

    data = await state.get_data()
    payload = LeadPayload(
        name=data["name"],
        phone=data["phone"],
        contact=data.get("contact"),
        source=data["source"],
        description=data["description"],
    )
    service = LeadService(session, settings)
    lead = await service.create_lead(current_user, payload)
    recipients = await service.notification_recipients_for_new_lead(lead, current_user)
    await NotificationService(bot, settings).send_new_lead_notifications(recipients, lead)
    await state.clear()

    await callback.message.edit_text(
        "Лид успешно создан.\n\n" + format_lead_card(lead, settings),
        reply_markup=lead_actions_keyboard(lead.id, SECTION_NEW),
    )
    await callback.message.answer("Главное меню снова доступно.", reply_markup=main_menu(current_user.role))
    await callback.answer()


@router.message(Command("myleads"))
@router.message(F.text == BTN_MY_LEADS)
async def show_my_leads(
    message: Message,
    current_user: User | None,
    session: AsyncSession,
    settings: Settings,
) -> None:
    if not _ensure_access(current_user):
        await message.answer("Доступ к разделу пока не выдан.")
        return
    await _render_section(message, current_user, session, settings, SECTION_MY)


@router.message(F.text == BTN_NEW_LEADS)
async def show_new_leads(
    message: Message,
    current_user: User | None,
    session: AsyncSession,
    settings: Settings,
) -> None:
    if not _ensure_access(current_user):
        await message.answer("Доступ к разделу пока не выдан.")
        return
    await _render_section(message, current_user, session, settings, SECTION_NEW)


@router.message(Command("overdue"))
@router.message(F.text == BTN_OVERDUE)
async def show_overdue(
    message: Message,
    current_user: User | None,
    session: AsyncSession,
    settings: Settings,
) -> None:
    if not _ensure_access(current_user):
        await message.answer("Доступ к разделу пока не выдан.")
        return
    await _render_section(message, current_user, session, settings, SECTION_OVERDUE)


@router.message(F.text == "Все лиды")
async def show_all_leads(
    message: Message,
    current_user: User | None,
    session: AsyncSession,
    settings: Settings,
) -> None:
    if not _ensure_access(current_user):
        await message.answer("Доступ к разделу пока не выдан.")
        return

    if current_user.role != Role.ADMIN:
        await message.answer("Раздел «Все лиды» доступен только администратору.")
        return

    await _render_section(message, current_user, session, settings, SECTION_ALL)


@router.callback_query(LeadOpenCallback.filter())
async def open_lead(
    callback: CallbackQuery,
    callback_data: LeadOpenCallback,
    current_user: User | None,
    session: AsyncSession,
    settings: Settings,
) -> None:
    if not _ensure_access(current_user):
        await callback.answer("Нет доступа.", show_alert=True)
        return
    await _open_lead_card(callback, current_user, session, settings, callback_data.lead_id, callback_data.section)


@router.callback_query(LeadBackCallback.filter())
async def back_to_list(
    callback: CallbackQuery,
    callback_data: LeadBackCallback,
    current_user: User | None,
    session: AsyncSession,
    settings: Settings,
) -> None:
    if not _ensure_access(current_user):
        await callback.answer("Нет доступа.", show_alert=True)
        return

    try:
        await _render_section(callback, current_user, session, settings, callback_data.section)
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)


@router.callback_query(LeadActionCallback.filter(F.action == "refresh"))
async def refresh_lead(
    callback: CallbackQuery,
    callback_data: LeadActionCallback,
    current_user: User | None,
    session: AsyncSession,
    settings: Settings,
) -> None:
    if not _ensure_access(current_user):
        await callback.answer("Нет доступа.", show_alert=True)
        return
    await _open_lead_card(callback, current_user, session, settings, callback_data.lead_id, callback_data.section)


@router.callback_query(LeadActionCallback.filter(F.action == "take"))
async def take_lead(
    callback: CallbackQuery,
    callback_data: LeadActionCallback,
    current_user: User | None,
    session: AsyncSession,
    settings: Settings,
    bot: Bot,
) -> None:
    if not _ensure_access(current_user):
        await callback.answer("Нет доступа.", show_alert=True)
        return

    service = LeadService(session, settings)
    lead = await service.get_lead_or_raise(callback_data.lead_id)
    try:
        lead = await service.take_in_work(lead, current_user)
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    recipients = await service.notification_recipients_for_assignment(lead, current_user)
    await NotificationService(bot, settings).send_assignment_notifications(recipients, lead)
    await callback.message.edit_text(
        format_lead_card(lead, settings),
        reply_markup=lead_actions_keyboard(lead.id, callback_data.section),
    )
    await callback.answer("Лид взят в работу.")


@router.callback_query(LeadActionCallback.filter(F.action == "assign"))
async def select_manager_for_lead(
    callback: CallbackQuery,
    callback_data: LeadActionCallback,
    current_user: User | None,
    session: AsyncSession,
    settings: Settings,
) -> None:
    if not _ensure_access(current_user):
        await callback.answer("Нет доступа.", show_alert=True)
        return

    service = LeadService(session, settings)
    lead = await service.get_lead_or_raise(callback_data.lead_id)
    if not service.can_assign_manager(current_user):
        await callback.answer("Назначать менеджера может только администратор.", show_alert=True)
        return

    managers = await UserService(session).users.list_managers(active_only=True)
    if not managers:
        await callback.answer("Сначала добавьте менеджеров в разделе «Менеджеры».", show_alert=True)
        return

    await callback.message.edit_text(
        f"Выберите ответственного для лида #{lead.id}.",
        reply_markup=manager_selection_keyboard(managers, lead.id, callback_data.section),
    )
    await callback.answer()


@router.callback_query(LeadAssignCallback.filter())
async def assign_lead_to_manager(
    callback: CallbackQuery,
    callback_data: LeadAssignCallback,
    current_user: User | None,
    session: AsyncSession,
    settings: Settings,
    bot: Bot,
) -> None:
    if not _ensure_access(current_user):
        await callback.answer("Нет доступа.", show_alert=True)
        return

    service = LeadService(session, settings)
    lead = await service.get_lead_or_raise(callback_data.lead_id)
    try:
        lead = await service.assign_manager(lead, callback_data.manager_id, current_user)
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    recipients = await service.notification_recipients_for_assignment(lead, current_user)
    await NotificationService(bot, settings).send_assignment_notifications(recipients, lead)
    await callback.message.edit_text(
        format_lead_card(lead, settings),
        reply_markup=lead_actions_keyboard(lead.id, callback_data.section),
    )
    await callback.answer("Ответственный обновлён.")


@router.callback_query(LeadActionCallback.filter(F.action == "status_menu"))
async def open_status_menu(
    callback: CallbackQuery,
    callback_data: LeadActionCallback,
    current_user: User | None,
    session: AsyncSession,
    settings: Settings,
) -> None:
    if not _ensure_access(current_user):
        await callback.answer("Нет доступа.", show_alert=True)
        return

    service = LeadService(session, settings)
    lead = await service.get_lead_or_raise(callback_data.lead_id)
    if not service.can_change_status(current_user, lead):
        await callback.answer("У вас нет прав на смену статуса.", show_alert=True)
        return

    await callback.message.edit_text(
        f"Выберите новый статус для лида #{lead.id}.",
        reply_markup=lead_status_keyboard(lead.id, callback_data.section),
    )
    await callback.answer()


@router.callback_query(LeadStatusCallback.filter())
async def set_status(
    callback: CallbackQuery,
    callback_data: LeadStatusCallback,
    current_user: User | None,
    session: AsyncSession,
    settings: Settings,
) -> None:
    if not _ensure_access(current_user):
        await callback.answer("Нет доступа.", show_alert=True)
        return

    service = LeadService(session, settings)
    lead = await service.get_lead_or_raise(callback_data.lead_id)
    try:
        status = LeadStatus(callback_data.status)
        lead = await service.change_status(lead, status, current_user)
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    await callback.message.edit_text(
        format_lead_card(lead, settings),
        reply_markup=lead_actions_keyboard(lead.id, callback_data.section),
    )
    await callback.answer("Статус обновлён.")


@router.callback_query(LeadActionCallback.filter(F.action.in_({"won", "lost"})))
async def quick_status(
    callback: CallbackQuery,
    callback_data: LeadActionCallback,
    current_user: User | None,
    session: AsyncSession,
    settings: Settings,
) -> None:
    if not _ensure_access(current_user):
        await callback.answer("Нет доступа.", show_alert=True)
        return

    service = LeadService(session, settings)
    lead = await service.get_lead_or_raise(callback_data.lead_id)
    target_status = LeadStatus.WON if callback_data.action == "won" else LeadStatus.LOST
    try:
        lead = await service.change_status(lead, target_status, current_user)
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    await callback.message.edit_text(
        format_lead_card(lead, settings),
        reply_markup=lead_actions_keyboard(lead.id, callback_data.section),
    )
    await callback.answer("Статус обновлён.")


@router.callback_query(LeadActionCallback.filter(F.action == "note"))
async def ask_for_note(
    callback: CallbackQuery,
    callback_data: LeadActionCallback,
    state: FSMContext,
    current_user: User | None,
    session: AsyncSession,
    settings: Settings,
) -> None:
    if not _ensure_access(current_user):
        await callback.answer("Нет доступа.", show_alert=True)
        return

    service = LeadService(session, settings)
    lead = await service.get_lead_or_raise(callback_data.lead_id)
    if not service.can_change_status(current_user, lead):
        await callback.answer("У вас нет прав на добавление заметки.", show_alert=True)
        return

    await state.set_state(LeadNoteStates.waiting_text)
    await state.update_data(lead_id=lead.id, section=callback_data.section)
    await callback.message.answer(
        f"Введите заметку для лида #{lead.id}.",
        reply_markup=cancel_keyboard(),
    )
    await callback.answer()


@router.message(LeadNoteStates.waiting_text)
async def save_note(
    message: Message,
    state: FSMContext,
    current_user: User | None,
    session: AsyncSession,
    settings: Settings,
) -> None:
    if not _ensure_access(current_user):
        await message.answer("Доступ не найден.")
        return

    data = await state.get_data()
    service = LeadService(session, settings)
    lead = await service.get_lead_or_raise(int(data["lead_id"]))

    try:
        lead = await service.add_note(lead, current_user, message.text or "")
    except ValueError as exc:
        await message.answer(str(exc))
        return

    await state.clear()
    await message.answer(
        "Заметка сохранена.\n\n" + format_lead_card(lead, settings),
        reply_markup=main_menu(current_user.role),
    )
