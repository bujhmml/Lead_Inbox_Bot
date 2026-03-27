from __future__ import annotations

from enum import Enum


class Role(str, Enum):
    ADMIN = "admin"
    MANAGER = "manager"

    @property
    def label(self) -> str:
        return {
            Role.ADMIN: "Администратор",
            Role.MANAGER: "Менеджер",
        }[self]


class LeadStatus(str, Enum):
    NEW = "new"
    IN_PROGRESS = "in_progress"
    WAITING = "waiting"
    WON = "won"
    LOST = "lost"

    @property
    def label(self) -> str:
        return {
            LeadStatus.NEW: "Новый",
            LeadStatus.IN_PROGRESS: "В работе",
            LeadStatus.WAITING: "Ожидает ответа",
            LeadStatus.WON: "Успешно закрыт",
            LeadStatus.LOST: "Потерян",
        }[self]

    @property
    def is_terminal(self) -> bool:
        return self in {LeadStatus.WON, LeadStatus.LOST}


VISIBLE_STATUSES: tuple[LeadStatus, ...] = (
    LeadStatus.NEW,
    LeadStatus.IN_PROGRESS,
    LeadStatus.WAITING,
    LeadStatus.WON,
    LeadStatus.LOST,
)
