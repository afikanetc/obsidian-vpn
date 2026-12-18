"""Рефералка: личная ссылка и счётчик приглашённых."""

from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery

from bot import texts
from bot.config import settings
from bot.db import db
from bot.keyboards import back_main
from bot.ui import edit

router = Router(name="referral")


@router.callback_query(F.data == "ref")
async def show_ref(call: CallbackQuery, bot: Bot) -> None:
    me = await bot.me()
    link = f"https://t.me/{me.username}?start=ref{call.from_user.id}"
    count = await db.count_referrals(call.from_user.id)

    text = texts.REF_INTRO.format(
        bonus=settings.referral_bonus_days, link=link, count=count
    )
    await edit(call, text, back_main())
    await call.answer()
