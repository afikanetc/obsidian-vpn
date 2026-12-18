"""Точка входа: запуск бота (python -m bot.main)."""

from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, ErrorEvent, MenuButtonWebApp, WebAppInfo

from bot.config import settings
from bot.db import db
from bot.handlers import routers
from bot.services import orders
from bot.web import start_web

log = logging.getLogger(__name__)

COMMANDS = [
    BotCommand(command="start", description="Главное меню"),
    BotCommand(command="menu", description="Меню"),
    BotCommand(command="tariffs", description="Тарифы без мини-приложения"),
    BotCommand(command="help", description="О сервисе"),
    BotCommand(command="id", description="Мой Telegram ID"),
]

ERROR_TEXT = (
    "😔 Что-то пошло не так на нашей стороне.\n\n"
    "Попробуй ещё раз через минуту. Если повторяется — напиши в поддержку."
)


def make_error_handler(bot: Bot):
    """Чтобы пользователь не оставался без ответа, если внутри что-то упало."""

    async def on_error(event: ErrorEvent) -> bool:
        log.exception("Ошибка при обработке апдейта: %s", event.exception)

        update = event.update
        chat_id: int | None = None
        if update.message is not None:
            chat_id = update.message.chat.id
        elif update.callback_query is not None:
            chat_id = update.callback_query.from_user.id
            try:
                await update.callback_query.answer(
                    "Что-то пошло не так, попробуй ещё раз", show_alert=True
                )
            except Exception:
                pass

        if chat_id is not None:
            try:
                await bot.send_message(chat_id, ERROR_TEXT)
            except Exception:
                pass
        return True

    return on_error


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    )

    if not settings.bot_token or ":" not in settings.bot_token:
        raise SystemExit(
            "\n\n❌ BOT_TOKEN не задан.\n"
            "1) Открой файл .env в корне проекта\n"
            "2) Вставь токен от @BotFather (/newbot) в строку BOT_TOKEN=\n"
            "3) Впиши свой ID в ADMIN_IDS= (узнать: @userinfobot)\n"
            "4) Сохрани файл и запусти снова\n\n"
            "Пошаговая инструкция — в файле START.md\n"
        )

    await db.connect(settings.db_path)

    bot = Bot(settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    orders.set_bot(bot)

    dp = Dispatcher(storage=MemoryStorage())
    for router in routers:
        dp.include_router(router)
    dp.errors.register(make_error_handler(bot))

    await bot.set_my_commands(COMMANDS)

    # кнопка «Меню» в чате открывает мини-приложение
    if settings.webapp_url:
        try:
            await bot.set_chat_menu_button(
                menu_button=MenuButtonWebApp(
                    text="Открыть OBSIDIAN",
                    web_app=WebAppInfo(url=settings.webapp_url),
                )
            )
        except Exception:
            log.warning("Не удалось поставить кнопку меню на %s", settings.webapp_url)

    web_runner = None
    if settings.web_port > 0:
        try:
            web_runner = await start_web(bot)
        except Exception:
            log.exception("Сервер мини-приложения не поднялся")

    if not settings.admin_ids:
        log.warning(
            "ADMIN_IDS пустой — админка и подтверждение оплат будут недоступны. "
            "Впиши свой ID в .env (узнать: @userinfobot)"
        )
    log.info("База данных: %s", settings.db_path)
    log.info("Провайдер VPN: %s", settings.vpn_provider)
    log.info("Бот запускается…")

    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        if web_runner is not None:
            await web_runner.cleanup()
        await bot.session.close()
        await db.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit) as exc:
        if str(exc):
            print(exc)
