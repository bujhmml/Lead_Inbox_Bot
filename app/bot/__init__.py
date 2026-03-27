from aiogram import Dispatcher


def register_routers(dispatcher: Dispatcher) -> None:
    from .handlers import common, errors, leads, managers, stats

    dispatcher.include_router(errors.router)
    dispatcher.include_router(leads.router)
    dispatcher.include_router(stats.router)
    dispatcher.include_router(managers.router)
    dispatcher.include_router(common.router)
