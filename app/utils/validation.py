from __future__ import annotations

import re


PHONE_RE = re.compile(r"^[0-9+()\- ]{5,32}$")


def _normalize(value: str) -> str:
    return " ".join(value.strip().split())


def clean_text(value: str, *, limit: int) -> str:
    normalized = _normalize(value)
    if not normalized:
        raise ValueError("Поле не должно быть пустым.")
    if len(normalized) > limit:
        raise ValueError(f"Поле не должно быть длиннее {limit} символов.")
    return normalized


def clean_optional_text(value: str | None, *, limit: int) -> str | None:
    if value is None:
        return None
    normalized = _normalize(value)
    if not normalized:
        return None
    if len(normalized) > limit:
        raise ValueError(f"Поле не должно быть длиннее {limit} символов.")
    return normalized


def clean_phone(value: str) -> str:
    normalized = _normalize(value)
    if not PHONE_RE.fullmatch(normalized):
        raise ValueError("Телефон должен содержать только цифры и символы + ( ) -.")
    return normalized


def parse_telegram_id(value: str) -> int:
    normalized = value.strip()
    if not normalized.isdigit():
        raise ValueError("Telegram ID должен быть положительным числом.")
    telegram_id = int(normalized)
    if telegram_id <= 0:
        raise ValueError("Telegram ID должен быть положительным числом.")
    return telegram_id
