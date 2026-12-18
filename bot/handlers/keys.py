"""Раздел «Мои ключи»: список доступов, конфиг и QR-код."""

from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery

from bot import texts
from bot.db import db
from bot.keyboards import key_actions, keys_list
from bot.services.delivery import msk, send_access, send_config_text
from bot.ui import edit

router = Router(name="keys")


@router.callback_query(F.data == "keys")
async def show_keys(call: CallbackQuery) -> None:
    accesses = await db.list_accesses(call.from_user.id)
    if not accesses:
        await edit(call, texts.KEYS_EMPTY, keys_list([]))
        await call.answer()
        return

    buttons = [
        (int(row["id"]), row["label"]) for row in accesses
    ]  # type: ignore[misc]
    await edit(call, texts.KEYS_INTRO, keys_list(buttons))
    await call.answer()


@router.callback_query(F.data.startswith("key:"))
async def show_key(call: CallbackQuery) -> None:
    access_id = int(call.data.split(":", 1)[1])
    access = await db.get_access(access_id, call.from_user.id)
    if access is None:
        await call.answer("Ключ не найден", show_alert=True)
        return

    sub = await db.active_subscription(call.from_user.id)
    until = msk(sub["expires_at"]) if sub is not None else "—"
    text = texts.KEY_CARD.format(label=access["label"], until=until)
    await edit(call, text, key_actions(access_id))
    await call.answer()


@router.callback_query(F.data.startswith("keycfg:"))
async def show_config(call: CallbackQuery, bot: Bot) -> None:
    access_id = int(call.data.split(":", 1)[1])
    await call.answer()
    await send_config_text(bot, call.from_user.id, access_id)


@router.callback_query(F.data.startswith("keyqr:"))
async def resend_qr(call: CallbackQuery, bot: Bot) -> None:
    access_id = int(call.data.split(":", 1)[1])
    await call.answer("Отправляю 🔄")
    await send_access(bot, call.from_user.id, access_id)
