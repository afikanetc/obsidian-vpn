"""Поддержка: контакт админа и частые вопросы."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.types import CallbackQuery

from bot import texts
from bot.config import settings
from bot.keyboards import support_kb
from bot.ui import edit

router = Router(name="support")


def support_username() -> str:
    """Из «@nick» или «https://t.me/nick» достаёт nick."""
    raw = (settings.support_contact or "").strip().rstrip("/")
    if "t.me/" in raw:
        raw = raw.split("t.me/", 1)[1]
    raw = raw.split("?")[0]
    return raw.lstrip("@")


@router.callback_query(F.data == "support")
async def show_support(call: CallbackQuery) -> None:
    username = support_username()
    contact = f"@{username}" if username else "@your_support"
    text = texts.SUPPORT_TEXT.format(contact=contact)
    await edit(call, text, support_kb(username, has_username=bool(username)))
    await call.answer()
