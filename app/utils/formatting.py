from __future__ import annotations

from datetime import datetime
from html import escape
from typing import TYPE_CHECKING

from app.config import Settings
from app.models import Lead, Role, User
from app.utils.datetime import normalize_datetime

if TYPE_CHECKING:
    from app.services.leads import StatsSnapshot
    from app.services.users import ManagerLoad


def format_datetime(value: datetime | None, settings: Settings) -> str:
    if value is None:
        return "—"
    local_dt = normalize_datetime(value).astimezone(settings.tzinfo)
    return local_dt.strftime("%d.%m.%Y %H:%M")


def format_user_name(user: User | None) -> str:
    if user is None:
        return "Не назначен"
    if user.full_name:
        return escape(user.full_name)
    if user.username:
        return f"@{escape(user.username)}"
    return f"ID {user.telegram_id}"


def format_lead_card(lead: Lead, settings: Settings) -> str:
    latest_note = lead.notes[0] if lead.notes else None
    note_text = latest_note.text if latest_note else "Нет заметок"
    return (
        f"<b>Лид #{lead.id}</b>\n"
        f"Имя: {escape(lead.name)}\n"
        f"Телефон: {escape(lead.phone)}\n"
        f"Telegram / контакт: {escape(lead.contact or 'Не указан')}\n"
        f"Источник: {escape(lead.source)}\n"
        f"Статус: {lead.status.label}\n"
        f"Ответственный: {format_user_name(lead.responsible_manager)}\n"
        f"Создан: {format_datetime(lead.created_at, settings)}\n"
        f"Обновлён: {format_datetime(lead.updated_at, settings)}\n"
        f"SLA первого ответа: {format_datetime(lead.first_response_deadline, settings)}\n"
        f"Просрочен: {'Да' if lead.is_overdue else 'Нет'}\n"
        f"Описание: {escape(lead.description or '—')}\n"
        f"Заметка: {escape(note_text)}"
    )


def format_lead_list_title(title: str, leads: list[Lead]) -> str:
    if not leads:
        return f"<b>{escape(title)}</b>\nСписок пока пуст."
    return f"<b>{escape(title)}</b>\nНайдено лидов: {len(leads)}"


def format_stats_text(
    stats: "StatsSnapshot",
    role: Role,
    manager_rows: list["ManagerLoad"],
) -> str:
    lines = [
        "<b>Статистика</b>",
        f"Всего в выборке: {stats.total_visible}",
        f"Новые: {stats.new}",
        f"В работе: {stats.in_progress}",
        f"Ожидают ответа: {stats.waiting}",
        f"Успешно закрыты: {stats.won}",
        f"Потеряны: {stats.lost}",
        f"Просрочены: {stats.overdue}",
        "",
        "<b>Сегодня</b>",
        f"Создано лидов: {stats.today_created}",
        f"Успешно закрыто: {stats.today_won}",
        f"Потеряно: {stats.today_lost}",
    ]

    if role == Role.ADMIN:
        lines.extend(["", "<b>Нагрузка менеджеров</b>"])
        if manager_rows:
            for row in manager_rows:
                lines.append(
                    f"{escape(row.manager.full_name)}: всего {row.total_leads}, активных {row.active_leads}",
                )
        else:
            lines.append("Менеджеры пока не добавлены.")

        if stats.top_manager_name:
            lines.extend(
                [
                    "",
                    f"Топ по закрытым лидам: {escape(stats.top_manager_name)} ({stats.top_manager_won})",
                ],
            )

    return "\n".join(lines)


def format_manager_rows(rows: list["ManagerLoad"]) -> str:
    if not rows:
        return "<b>Менеджеры</b>\nСписок пока пуст."

    lines = ["<b>Менеджеры</b>"]
    for row in rows:
        lines.append(
            f"{escape(row.manager.full_name)} | ID {row.manager.telegram_id} | "
            f"всего лидов: {row.total_leads} | активных: {row.active_leads}",
        )
    return "\n".join(lines)


def format_help_text(project_name: str, role: Role | None) -> str:
    role_line = role.label if role else "Гость"
    return (
        f"<b>{escape(project_name)}</b>\n"
        f"Ваша роль: {escape(role_line)}\n\n"
        "Команды:\n"
        "/start - открыть приветствие\n"
        "/menu - показать главное меню\n"
        "/newlead - создать лид по шагам\n"
        "/myleads - показать мои лиды\n"
        "/overdue - показать просроченные лиды\n"
        "/stats - показать статистику\n"
        "/help - показать эту подсказку\n\n"
        "Если доступа пока нет, попросите администратора добавить ваш Telegram ID."
    )
