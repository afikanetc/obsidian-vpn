"""Админка: статистика и рассылка."""

from __future__ import annotations

import asyncio
import logging
import re

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    WebAppInfo,
)

from bot import texts
from bot.config import is_admin, settings
from bot.db import db
from bot.keyboards import admin_menu, broadcast_confirm
from bot.services.delivery import send_access
from bot.services.orders import activate_plan
from bot.plans import get_plan
from bot.states import AdminBroadcast
from bot.ui import edit, fmt_date

router = Router(name="admin")
log = logging.getLogger(__name__)


@router.message(Command("admin"))
async def cmd_admin(message: Message, bot: Bot) -> None:
    if not is_admin(message.from_user.id):
        await message.answer("Команда доступна только админу.")
        return
    from bot.handlers.start import _clean, _remember

    await _clean(bot, message)
    stats = await db.stats()
    sent = await message.answer(texts.ADMIN_MENU.format(**stats), reply_markup=admin_menu())
    _remember(message.chat.id, sent.message_id)


@router.callback_query(F.data == "admin")
async def admin_panel(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        await call.answer("Только для админа", show_alert=True)
        return
    await state.clear()
    stats = await db.stats()
    await edit(call, texts.ADMIN_MENU.format(**stats), admin_menu())
    await call.answer()


@router.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Отменено.", reply_markup=admin_menu())


# ── выдать подписку вручную: /gift <id> <тариф> ─────────────
@router.message(Command("gift"))
async def gift(message: Message, command: CommandObject) -> None:
    if not is_admin(message.from_user.id):
        return
    args = (command.args or "").split()
    if len(args) != 2 or not args[0].isdigit() or get_plan(args[1]) is None:
        await message.answer("Формат: <code>/gift 123456789 month</code> (тарифы: month, quarter, year)")
        return

    tg_id, code = int(args[0]), args[1]
    plan = get_plan(code)
    _sub_id, expires, access_id = await activate_plan(tg_id, plan)
    await message.answer(f"✅ Выдал {plan.title} пользователю {tg_id} до {fmt_date(expires)}")
    try:
        await message.bot.send_message(
            tg_id, texts.GIFT_TITLE + f"\n\nТариф: <b>{plan.title}</b> до <b>{fmt_date(expires)}</b>"
        )
        await send_access(message.bot, tg_id, access_id)
    except Exception:
        log.warning("Не смог уведомить %s", tg_id)


# ── рассылка ────────────────────────────────────────────────
@router.callback_query(F.data == "adm:broadcast")
async def broadcast_start(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        await call.answer("Только для админа", show_alert=True)
        return
    await state.set_state(AdminBroadcast.waiting_text)
    await edit(call, texts.BROADCAST_PROMPT, None)
    await call.answer()


@router.message(AdminBroadcast.waiting_text)
async def broadcast_text(message: Message, state: FSMContext) -> None:
    await state.update_data(html=message.html_text)
    await state.set_state(AdminBroadcast.confirm)
    await message.answer(
        "Так увидят пользователи:\n\n" + (message.html_text or ""),
        reply_markup=broadcast_confirm(),
    )


@router.callback_query(AdminBroadcast.confirm, F.data == "adm:bcast_go")
async def broadcast_go(call: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    html = data.get("html")
    await state.clear()
    if not html:
        await call.answer("Текст пустой", show_alert=True)
        return

    await edit(call, texts.BROADCAST_STARTED, None)
    await call.answer()

    user_ids = await db.all_user_ids()
    ok = fail = 0
    for chunk_start in range(0, len(user_ids), 25):
        chunk = user_ids[chunk_start : chunk_start + 25]
        for user_id in chunk:
            try:
                await bot.send_message(user_id, html)
                ok += 1
            except Exception:
                fail += 1
        await asyncio.sleep(1)  # не упираемся в лимиты Telegram

    await bot.send_message(
        call.from_user.id, texts.BROADCAST_DONE.format(ok=ok, fail=fail), reply_markup=admin_menu()
    )



def tariffs_post(webapp_url: str) -> InlineKeyboardMarkup:
    """Кнопка «Оформить подписку» открывает мини-приложение сразу на тарифах."""
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="Оформить подписку",
            web_app=WebAppInfo(url=f"{webapp_url}?startapp=tariffs"),
        )],
        [InlineKeyboardButton(
            text="Тарифы в боте (без приложения)",
            url=f"https://t.me/{(settings.bot_username or '').lstrip('@')}?start=tariffs"
            if settings.bot_username
            else webapp_url,
        )],
    ])
    return kb


@router.message(Command("post"))
async def cmd_post(message: Message, command: CommandObject, bot: Bot) -> None:
    """Пост с тарифами в канал: /post @channel или /post -1001234567890."""
    if not is_admin(message.from_user.id):
        await message.answer("Команда доступна только админу.")
        return
    if not command.args:
        await message.answer(
            "Куда отправить? Напиши так:\n"
            "<code>/post @my_channel</code>\n"
            "или\n<code>/post -1001234567890</code>"
        )
        return

    target = command.args.strip()
    if not settings.webapp_url:
        await message.answer(
            "Сначала задай <code>DOMAIN</code> (или <code>WEBAPP_URL</code>) в .env — "
            "Telegram не открывает мини-приложение по локальному адресу."
        )
        return

    text = (
        "<b>OBSIDIAN VPN</b>\n\n"
        "Быстрый и приватный интернет: один ключ, два устройства в подписке, "
        "работает в Happ и INCY.\n\n"
        "Нажми «Оформить подписку» — тарифы откроются внутри Telegram."
    )
    try:
        sent = await bot.send_message(target, text, reply_markup=tariffs_post(settings.webapp_url))
    except TelegramAPIError as e:
        await message.answer(
            "Не получилось отправить.\n"
            "Добавь бота админом в канал и проверь адрес.\n\n"
            f"<code>{e}</code>"
        )
        return
    try:
        await bot.pin_chat_message(
            chat_id=sent.chat.id, message_id=sent.message_id, disable_notification=True
        )
    except TelegramAPIError:
        pass
    await message.answer("Пост с тарифами отправлен и закреплён.")
