from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Final
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv


BASE_DIR: Final[Path] = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH: Final[Path] = BASE_DIR / "data" / "leadflow.db"
DEFAULT_TIMEZONE: Final[str] = "Europe/Kyiv"
TIMEZONE_ALIASES: Final[dict[str, str]] = {
    "Europe/Kiev": DEFAULT_TIMEZONE,
}

load_dotenv(BASE_DIR / ".env")


def _get_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _get_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return int(value.strip())
    except ValueError as exc:
        raise RuntimeError(f"Переменная окружения {name} должна быть целым числом.") from exc


def _parse_admin_ids(raw_value: str | None) -> tuple[int, ...]:
    if not raw_value:
        return ()

    result: list[int] = []
    for chunk in raw_value.split(","):
        normalized = chunk.strip()
        if not normalized:
            continue
        if not normalized.isdigit():
            raise RuntimeError("ADMIN_IDS должен содержать только числовые Telegram ID через запятую.")
        result.append(int(normalized))
    return tuple(dict.fromkeys(result))


def _normalize_timezone_name(raw_value: str | None) -> str:
    timezone_name = (raw_value or "").strip() or DEFAULT_TIMEZONE
    return TIMEZONE_ALIASES.get(timezone_name, timezone_name)


@dataclass(slots=True, frozen=True)
class Settings:
    project_name: str
    bot_token: str
    database_url: str
    admin_ids: tuple[int, ...]
    timezone: str
    sla_minutes: int
    enable_api: bool
    api_host: str
    api_port: int
    api_token: str
    seed_demo_data: bool
    overdue_scan_interval_seconds: int
    log_level: str

    @property
    def tzinfo(self) -> ZoneInfo:
        try:
            return ZoneInfo(self.timezone)
        except ZoneInfoNotFoundError as exc:
            raise RuntimeError(f"Некорректная TIMEZONE: {self.timezone}") from exc

    @classmethod
    def from_env(cls) -> "Settings":
        database_url = os.getenv("DATABASE_URL")
        if not database_url:
            database_url = f"sqlite+aiosqlite:///{DEFAULT_DB_PATH.as_posix()}"

        settings = cls(
            project_name=os.getenv("PROJECT_NAME", "LeadFlow Bot").strip() or "LeadFlow Bot",
            bot_token=os.getenv("BOT_TOKEN", "").strip(),
            database_url=database_url,
            admin_ids=_parse_admin_ids(os.getenv("ADMIN_IDS")),
            timezone=_normalize_timezone_name(os.getenv("TIMEZONE", DEFAULT_TIMEZONE)),
            sla_minutes=_get_int("SLA_MINUTES", 15),
            enable_api=_get_bool("ENABLE_API", False),
            api_host=os.getenv("API_HOST", "0.0.0.0").strip() or "0.0.0.0",
            api_port=_get_int("API_PORT", 8000),
            api_token=os.getenv("API_TOKEN", "").strip(),
            seed_demo_data=_get_bool("SEED_DEMO_DATA", True),
            overdue_scan_interval_seconds=_get_int("OVERDUE_SCAN_INTERVAL_SECONDS", 60),
            log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO",
        )

        if not settings.bot_token:
            raise RuntimeError("Не найден BOT_TOKEN. Добавьте его в .env.")
        if settings.enable_api and not settings.api_token:
            raise RuntimeError("Для ENABLE_API=true требуется указать API_TOKEN.")
        return settings
