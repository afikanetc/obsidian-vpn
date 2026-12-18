"""Создание доступа после оплаты: подписка + ключ + бонус пригласившему."""

from __future__ import annotations

import logging
from datetime import datetime

from aiogram import Bot

from bot.config import settings
from bot.db import db
from bot.plans import Plan
from bot.services.vpn import get_provider
from bot.texts import DIVIDER

log = logging.getLogger(__name__)


async def activate_plan(
    tg_id: int,
    plan: Plan,
    *,
    paid: bool = True,
    devices: int | None = None,
) -> tuple[int, datetime, int]:
    """Активирует/продлевает подписку и выдаёт новый ключ.

    Возвращает (id подписки, дата окончания, id ключа).
    devices — лимит устройств, выбранный пользователем (по умолчанию из тарифа).
    paid=False — пробный период, бонус пригласившему не начисляем.
    """
    limit = devices or plan.devices
    sub_id, expires = await db.activate_subscription(
        tg_id, plan.code, plan.days, limit
    )
    provider = get_provider()
    access = await provider.create_access(tg_id=tg_id, devices=limit, days=plan.days)
    access_id = await db.add_access(
        tg_id, sub_id, provider.name, access.label, access.config,
        platform=access.label.split("·")[0].strip() if "·" in access.label else None,
    )
    await db.add_event(tg_id, "purchase", f"{plan.title} · до {limit} устройств")

    if paid:
        await reward_referrer(tg_id)
    return sub_id, expires, access_id


async def reward_referrer(tg_id: int) -> None:
    """Начисляет пригласившему бонусные дни (один раз на пользователя)."""
    user = await db.get_user(tg_id)
    if user is None or not user["referrer_id"] or user["referrer_rewarded"]:
        return

    referrer_id = int(user["referrer_id"])
    await db.mark_referrer_rewarded(tg_id)
    new_expires = await db.extend_subscription(referrer_id, settings.referral_bonus_days)
    if new_expires is None:
        return

    log.info("Реферальный бонус: %s +%s дней", referrer_id, settings.referral_bonus_days)
    try:
        await _notify_referrer(referrer_id, new_expires)
    except Exception:  # пользователь мог заблокировать бота
        log.warning("Не удалось уведомить пригласившего %s", referrer_id)


_shared_bot: Bot | None = None


def set_bot(bot: Bot) -> None:
    """main.py запоминает бота здесь, чтобы сервисы могли слать уведомления."""
    global _shared_bot
    _shared_bot = bot


def get_bot() -> Bot:
    if _shared_bot is None:
        raise RuntimeError("Бот ещё не инициализирован")
    return _shared_bot


async def _notify_referrer(referrer_id: int, expires: datetime) -> None:
    await get_bot().send_message(
        referrer_id,
        "🎁 <b>Бонус за друга!</b>\n"
        f"{DIVIDER}\n\n"
        f"Твой друг купил подписку — начисляем <b>+{settings.referral_bonus_days} дней</b>.\n"
        f"Теперь доступ активен до <b>{expires:%d.%m.%Y}</b>.",
    )
