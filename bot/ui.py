"""Общие помощники интерфейса: редактирование одного сообщения и карточка меню."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from html import escape

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from bot.config import is_admin, settings
from bot.db import db, parse_iso
from bot.keyboards import main_menu
from bot.texts import DIVIDER, MAIN_STATUS_ACTIVE, MAIN_STATUS_NONE

MSK = timezone(timedelta(hours=3))


def fmt_date(value: datetime | str) -> str:
    moment = parse_iso(value) if isinstance(value, str) else value
    return moment.astimezone(MSK).strftime("%d.%m.%Y")


def days_left(expires_iso: str) -> int:
    delta = parse_iso(expires_iso) - datetime.now(timezone.utc)
    return max(0, delta.days + (1 if delta.seconds > 0 else 0))


async def edit(call: CallbackQuery, text: str, kb: InlineKeyboardMarkup | None = None) -> None:
    """Меняет текст того же сообщения — так бот не засоряет чат."""
    message = call.message
    if not isinstance(message, Message):
        await call.bot.send_message(call.from_user.id, text, reply_markup=kb)
        return
    try:
        await message.edit_text(text, reply_markup=kb)
    except TelegramBadRequest as exc:
        if "message is not modified" in str(exc):
            return
        try:
            await message.answer(text, reply_markup=kb)
        except TelegramBadRequest:
            await call.bot.send_message(call.from_user.id, text, reply_markup=kb)


async def main_card(tg_id: int) -> tuple[str, InlineKeyboardMarkup]:
    """Главный экран: имя, статус подписки и кнопки."""
    user = await db.get_user(tg_id)
    name = (user["full_name"] if user else "друг") or "друг"
    name = escape(name.split()[0])

    sub = await db.active_subscription(tg_id)
    if sub is not None:
        status = MAIN_STATUS_ACTIVE.format(until=fmt_date(sub["expires_at"]), days=days_left(sub["expires_at"]))
        status += f"\n📱 Устройств: <b>{sub['devices']}</b>"
    else:
        status = MAIN_STATUS_NONE

    text = (
        "🔥 <b>OBSIDIAN VPN</b>\n\n"
        "📊 Скорость без компромиссов\n"
        "😈 Защита и конфиденциальность\n"
        "🥰 Свобода доступа без границ\n\n"
        f"{DIVIDER}\n\n"
        f"👤 <b>{name}</b>\n"
        f"{status}\n\n"
        f"{DIVIDER}\n"
        "Выбери действие 👇"
    )
    return text, main_menu(
        is_admin=is_admin(tg_id),
        has_sub=sub is not None,
        webapp_url=settings.webapp_url,
    )
