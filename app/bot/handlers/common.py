from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from app.bot.keyboards.reply import (
    BTN_CANCEL,
    BTN_CREATE_LEAD,
    BTN_HELP,
    BTN_MANAGERS,
    BTN_MENU,
    BTN_STATS,
    main_menu,
)
from app.config import Settings
from app.models import User
from app.utils.formatting import format_help_text


router = Router()

NO_ACCESS_TEXT = (
    "У вас пока нет доступа к боту.\n"
    "Попросите администратора добавить ваш Telegram ID в список менеджеров или администраторов."
)


def has_access(user: User | None) -> bool:
    return user is not None and user.is_active


@router.message(Command("start"))
async def command_start(message: Message, current_user: User | None, settings: Settings) -> None:
    if not has_access(current_user):
        await message.answer(NO_ACCESS_TEXT)
        return

    await message.answer(
        f"Добро пожаловать в {settings.project_name}.\n"
        "Используйте меню ниже, чтобы открыть лиды, статистику или создать новую заявку.",
        reply_markup=main_menu(current_user.role),
    )


@router.message(Command("help"))
@router.message(F.text == BTN_HELP)
async def command_help(message: Message, current_user: User | None, settings: Settings) -> None:
    await message.answer(format_help_text(settings.project_name, current_user.role if current_user else None))


@router.message(Command("menu"))
@router.message(F.text == BTN_MENU)
async def command_menu(message: Message, current_user: User | None) -> None:
    if not has_access(current_user):
        await message.answer(NO_ACCESS_TEXT)
        return

    await message.answer("Главное меню открыто.", reply_markup=main_menu(current_user.role))


@router.message(F.text == BTN_CANCEL)
async def cancel_action(message: Message, state: FSMContext, current_user: User | None) -> None:
    await state.clear()
    if not has_access(current_user):
        await message.answer(NO_ACCESS_TEXT)
        return
    await message.answer("Действие отменено.", reply_markup=main_menu(current_user.role))


@router.message(F.text == BTN_MANAGERS)
async def managers_hint(message: Message) -> None:
    await message.answer("Откройте раздел менеджеров из главного меню администратора.")


@router.message(F.text == BTN_STATS)
async def stats_hint(message: Message) -> None:
    await message.answer("Используйте раздел статистики из меню или команду /stats.")


@router.message(F.text == BTN_CREATE_LEAD)
async def create_lead_hint(message: Message) -> None:
    await message.answer("Используйте кнопку создания лида или команду /newlead.")


@router.message()
async def fallback_message(message: Message, current_user: User | None) -> None:
    if not has_access(current_user):
        await message.answer(NO_ACCESS_TEXT)
        return

    await message.answer(
        "Не удалось распознать действие. Выберите пункт из меню или используйте /help.",
        reply_markup=main_menu(current_user.role),
    )
