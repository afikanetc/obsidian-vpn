from __future__ import annotations

import logging
from html import escape
from pathlib import Path

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import CallbackQuery, FSInputFile, Message

from bot import texts
from bot.db import db
from bot.keyboards import about_kb, plans_menu
from bot.texts import BANNED, WELCOME
from bot.ui import edit, main_card

router = Router(name="start")
log = logging.getLogger(__name__)

_ASSETS = Path(__file__).resolve().parent.parent.parent / "assets"
WELCOME_PHOTO = next(
    (p for p in (_ASSETS / "welcome.png", _ASSETS / "welcome.jpg") if p.is_file()),
    _ASSETS / "welcome.png",
)


async def register(message: Message, payload: str | None = None) -> bool:
    """Создаёт/обновляет пользователя. Возвращает False, если он заблокирован."""
    custom = [
        e.custom_emoji_id
        for e in (message.entities or [])
        if getattr(e, "type", "") == "custom_emoji" and e.custom_emoji_id
    ]
    if custom:
        log.info("CUSTOM_EMOJI_IDS=%s", custom)

    ref_id: int | None = None
    if payload and payload.startswith("ref"):
        tail = payload[3:]
        if tail.isdigit():
            ref_id = int(tail)

    user = await db.ensure_user(
        tg_id=message.from_user.id,
        username=message.from_user.username,
        full_name=message.from_user.full_name,
        referrer_id=ref_id,
    )
    if user["is_blocked"]:
        await message.answer(BANNED)
        return False
    return True


_old: dict[int, list[int]] = {}


async def _clean(bot: Bot, message: Message) -> None:
    """Удаляет команду и прошлый экран бота — в чате остаётся только новый."""
    for mid in _old.pop(message.chat.id, []):
        try:
            await bot.delete_message(message.chat.id, mid)
        except Exception:
            pass
    try:
        await message.delete()
    except Exception:
        pass


def _remember(chat_id: int, message_id: int) -> None:
    _old[chat_id] = [message_id]


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, bot: Bot) -> None:
    if not await register(message, command.args):
        return
    await _clean(bot, message)
    if (command.args or "").strip().lower() in {"tariffs", "buy", "plans"}:
        sent = await message.answer(texts.BUY_INTRO, reply_markup=plans_menu())
        _remember(message.chat.id, sent.message_id)
        return
    _text, kb = await main_card(message.from_user.id)
    welcome = WELCOME.format(name=escape(message.from_user.first_name or "друг"))
    if WELCOME_PHOTO.is_file():
        sent = await message.answer_photo(
            FSInputFile(WELCOME_PHOTO), caption=welcome, reply_markup=kb
        )
    else:
        sent = await message.answer(welcome, reply_markup=kb)
    _remember(message.chat.id, sent.message_id)
    try:
        await bot.pin_chat_message(
            chat_id=sent.chat.id, message_id=sent.message_id, disable_notification=True
        )
    except Exception:
        pass


@router.message(Command("menu"))
async def cmd_menu(message: Message, bot: Bot) -> None:
    if not await register(message):
        return
    await _clean(bot, message)
    text, kb = await main_card(message.from_user.id)
    sent = await message.answer(text, reply_markup=kb)
    _remember(message.chat.id, sent.message_id)


@router.message(Command("help"))
async def cmd_help(message: Message, bot: Bot) -> None:
    await _clean(bot, message)
    sent = await message.answer(texts.ABOUT, reply_markup=about_kb())
    _remember(message.chat.id, sent.message_id)


@router.message(Command("id"))
async def cmd_id(message: Message, bot: Bot) -> None:
    """Показывает твой числовой Telegram ID — его вписывают в ADMIN_IDS."""
    await _clean(bot, message)
    sent = await message.answer(
        f"🆔 Твой Telegram ID: <code>{message.from_user.id}</code>"
    )
    _remember(message.chat.id, sent.message_id)


@router.callback_query(F.data == "menu")
async def back_to_menu(call: CallbackQuery) -> None:
    text, kb = await main_card(call.from_user.id)
    await edit(call, text, kb)
    await call.answer()


@router.callback_query(F.data == "about")
async def about(call: CallbackQuery) -> None:
    await edit(call, texts.ABOUT, about_kb())
    await call.answer()


@router.message(Command("tariffs"))
async def cmd_tariffs(message: Message, bot: Bot) -> None:
    """Тарифы прямо в чате — если мини-приложение не открылось."""
    if not await register(message):
        return
    await _clean(bot, message)
    sent = await message.answer(texts.BUY_INTRO, reply_markup=plans_menu())
    _remember(message.chat.id, sent.message_id)
