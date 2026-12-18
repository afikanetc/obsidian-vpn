"""Пробный период: 3 дня бесплатно, один раз на аккаунт."""

from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery

from bot import texts
from bot.db import db
from bot.plans import TRIAL_CODE, TRIAL_DAYS, TRIAL_DEVICES, Plan
from bot.services.delivery import send_access
from bot.services.orders import activate_plan
from bot.ui import edit, main_card

router = Router(name="trial")

TRIAL_PLAN = Plan(
    code=TRIAL_CODE,
    title="Пробный период",
    days=TRIAL_DAYS,
    devices=TRIAL_DEVICES,
    price_rub=0,
    stars=0,
    emoji="🎁",
)


@router.callback_query(F.data == "trial")
async def start_trial(call: CallbackQuery, bot: Bot) -> None:
    user = await db.get_user(call.from_user.id)
    if user is not None and user["trial_used"]:
        await call.answer("🎁 Пробный период уже использован", show_alert=True)
        return

    await db.mark_trial_used(call.from_user.id)
    _sub_id, _expires, access_id = await activate_plan(call.from_user.id, TRIAL_PLAN, paid=False)

    text, kb = await main_card(call.from_user.id)
    await edit(call, text, kb)
    await call.answer("Пробный период активирован 🎉")
    await send_access(bot, call.from_user.id, access_id, title="🎁 <b>Твой пробный ключ</b>")
