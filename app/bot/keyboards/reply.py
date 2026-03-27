from __future__ import annotations

from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

from app.models import Role


BTN_NEW_LEADS = "Новые лиды"
BTN_MY_LEADS = "Мои лиды"
BTN_ALL_LEADS = "Все лиды"
BTN_OVERDUE = "Просроченные"
BTN_CREATE_LEAD = "Создать лид"
BTN_STATS = "Статистика"
BTN_MANAGERS = "Менеджеры"
BTN_HELP = "Помощь"
BTN_CANCEL = "Отмена"
BTN_SKIP = "Пропустить"
BTN_MENU = "Главное меню"


def _row(*labels: str) -> list[KeyboardButton]:
    return [KeyboardButton(text=label) for label in labels]


def main_menu(role: Role) -> ReplyKeyboardMarkup:
    if role == Role.ADMIN:
        keyboard = [
            _row(BTN_NEW_LEADS, BTN_MY_LEADS),
            _row(BTN_ALL_LEADS, BTN_OVERDUE),
            _row(BTN_CREATE_LEAD, BTN_STATS),
            _row(BTN_MANAGERS, BTN_HELP),
        ]
    else:
        keyboard = [
            _row(BTN_NEW_LEADS, BTN_MY_LEADS),
            _row(BTN_OVERDUE, BTN_CREATE_LEAD),
            _row(BTN_STATS, BTN_HELP),
        ]

    return ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True)


def cancel_keyboard(with_skip: bool = False) -> ReplyKeyboardMarkup:
    rows = [[KeyboardButton(text=BTN_CANCEL)]]
    if with_skip:
        rows[0].insert(0, KeyboardButton(text=BTN_SKIP))
    rows.append([KeyboardButton(text=BTN_MENU)])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)
