from __future__ import annotations

import asyncio
import contextlib
import logging

import uvicorn
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand

from app.api import create_api_app
from app.bot import register_routers
from app.bot.middlewares.auth import AuthMiddleware
from app.bot.middlewares.db import DbSessionMiddleware
from app.config import Settings
from app.db.session import create_session_factory
from app.db.setup import initialize_database
from app.services.leads import LeadService


logger = logging.getLogger(__name__)


async def run_overdue_monitor(settings: Settings, session_factory) -> None:
    while True:
        try:
            async with session_factory() as session:
                updated = await LeadService(session, settings).refresh_overdue_flags()
                if updated:
                    logger.info("Обновлены флаги просрочки: %s", updated)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Ошибка в фоновой проверке SLA")
        await asyncio.sleep(settings.overdue_scan_interval_seconds)


async def set_bot_commands(bot: Bot) -> None:
    await bot.set_my_commands(
        [
            BotCommand(command="start", description="Открыть бота"),
            BotCommand(command="menu", description="Показать главное меню"),
            BotCommand(command="newlead", description="Создать лид"),
            BotCommand(command="myleads", description="Мои лиды"),
            BotCommand(command="overdue", description="Просроченные лиды"),
            BotCommand(command="stats", description="Статистика"),
            BotCommand(command="help", description="Помощь"),
        ],
    )


def setup_logging(settings: Settings) -> None:
    logging.basicConfig(
        level=getattr(logging, settings.log_level, logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


async def main() -> None:
    settings = Settings.from_env()
    setup_logging(settings)

    engine, session_factory = create_session_factory(settings.database_url)
    await initialize_database(engine, session_factory, settings)

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    await set_bot_commands(bot)

    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher.update.outer_middleware(DbSessionMiddleware(session_factory, settings))
    dispatcher.message.outer_middleware(AuthMiddleware())
    dispatcher.callback_query.outer_middleware(AuthMiddleware())
    register_routers(dispatcher)

    api_server: uvicorn.Server | None = None
    api_task: asyncio.Task | None = None

    overdue_task = asyncio.create_task(run_overdue_monitor(settings, session_factory))

    if settings.enable_api:
        api_app = create_api_app(session_factory, settings, bot)
        api_server = uvicorn.Server(
            uvicorn.Config(
                api_app,
                host=settings.api_host,
                port=settings.api_port,
                log_level=settings.log_level.lower(),
            ),
        )
        api_task = asyncio.create_task(api_server.serve())
        logger.info("API запущен на %s:%s", settings.api_host, settings.api_port)

    try:
        await bot.delete_webhook(drop_pending_updates=True)
        logger.info("Запуск polling для %s", settings.project_name)
        await dispatcher.start_polling(bot)
    finally:
        overdue_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await overdue_task

        if api_server and api_task:
            api_server.should_exit = True
            with contextlib.suppress(asyncio.CancelledError):
                await api_task

        await bot.session.close()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
