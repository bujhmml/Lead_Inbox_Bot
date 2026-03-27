from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import ManagerActionCallback
from app.bot.keyboards.inline import managers_keyboard
from app.bot.keyboards.reply import BTN_MANAGERS, cancel_keyboard, main_menu
from app.bot.states import AddManagerStates
from app.models import Role, User
from app.services.users import UserService
from app.utils.formatting import format_manager_rows
from app.utils.validation import parse_telegram_id


router = Router()


def _is_admin(user: User | None) -> bool:
    return user is not None and user.is_active and user.role == Role.ADMIN


async def _render_managers(
    target: Message | CallbackQuery,
    session: AsyncSession,
) -> None:
    rows = await UserService(session).list_managers_with_load()
    text = format_manager_rows(rows)
    keyboard = managers_keyboard(rows)

    if isinstance(target, CallbackQuery):
        await target.message.edit_text(text, reply_markup=keyboard)
        await target.answer()
    else:
        await target.answer(text, reply_markup=keyboard)


@router.message(F.text == BTN_MANAGERS)
async def show_managers(
    message: Message,
    current_user: User | None,
    session: AsyncSession,
) -> None:
    if not _is_admin(current_user):
        await message.answer("Раздел менеджеров доступен только администратору.")
        return
    await _render_managers(message, session)


@router.callback_query(ManagerActionCallback.filter(F.action == "add"))
async def start_add_manager(
    callback: CallbackQuery,
    state: FSMContext,
    current_user: User | None,
) -> None:
    if not _is_admin(current_user):
        await callback.answer("Доступно только администратору.", show_alert=True)
        return

    await state.clear()
    await state.set_state(AddManagerStates.waiting_telegram_id)
    await callback.message.answer(
        "Введите Telegram ID менеджера.",
        reply_markup=cancel_keyboard(),
    )
    await callback.answer()


@router.message(AddManagerStates.waiting_telegram_id)
async def add_manager_id(
    message: Message,
    state: FSMContext,
) -> None:
    try:
        telegram_id = parse_telegram_id(message.text or "")
    except ValueError as exc:
        await message.answer(str(exc))
        return

    await state.update_data(telegram_id=telegram_id)
    await state.set_state(AddManagerStates.waiting_name)
    await message.answer("Введите имя менеджера, как оно будет отображаться в боте.")


@router.message(AddManagerStates.waiting_name)
async def add_manager_name(
    message: Message,
    state: FSMContext,
    current_user: User | None,
    session: AsyncSession,
) -> None:
    if not _is_admin(current_user):
        await message.answer("Доступно только администратору.")
        return

    from app.utils.validation import clean_text

    try:
        full_name = clean_text(message.text or "", limit=128)
    except ValueError as exc:
        await message.answer(str(exc))
        return

    data = await state.get_data()
    try:
        manager = await UserService(session).add_manager(data["telegram_id"], full_name)
    except ValueError as exc:
        await message.answer(str(exc))
        return

    await state.clear()
    await message.answer(
        f"Менеджер {manager.full_name} добавлен.",
        reply_markup=main_menu(current_user.role),
    )


@router.callback_query(ManagerActionCallback.filter(F.action == "remove"))
async def remove_manager(
    callback: CallbackQuery,
    callback_data: ManagerActionCallback,
    current_user: User | None,
    session: AsyncSession,
) -> None:
    if not _is_admin(current_user):
        await callback.answer("Доступно только администратору.", show_alert=True)
        return

    try:
        manager = await UserService(session).remove_manager(callback_data.manager_id)
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    await callback.answer(f"Менеджер {manager.full_name} удалён.")
    await _render_managers(callback, session)
