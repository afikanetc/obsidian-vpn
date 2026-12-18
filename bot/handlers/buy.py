"""Каталог тарифов и оплата: Telegram Stars и перевод с ручной проверкой."""

from __future__ import annotations

import logging

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, LabeledPrice, Message, PreCheckoutQuery

from bot import texts
from bot.config import is_admin, settings
from bot.db import db
from bot.keyboards import back_main, manual_paid, payment_review, plan_card, plans_menu
from bot.plans import get_plan, normalize_devices, normalize_months, plan_for_months
from bot.services.delivery import send_access
from bot.services.orders import activate_plan
from bot.ui import edit, fmt_date

router = Router(name="buy")
log = logging.getLogger(__name__)


@router.callback_query(F.data == "buy")
async def show_plans(call: CallbackQuery) -> None:
    await edit(call, texts.BUY_INTRO, plans_menu())
    await call.answer()


@router.callback_query(F.data.startswith("plan:"))
async def show_plan(call: CallbackQuery) -> None:
    code = call.data.split(":", 1)[1]
    plan = get_plan(code)
    if plan is None:
        await call.answer("Такой тариф не найден", show_alert=True)
        return

    text = texts.PLAN_CARD.format(
        emoji=plan.emoji,
        title=plan.title,
        days=plan.days,
        devices=plan.devices,
        price=plan.price_rub,
        stars=plan.stars,
        note=f"<i>{plan.note}</i>" if plan.note else "",
    )
    await edit(call, text, plan_card(code))
    await call.answer()


# ── Telegram Stars ──────────────────────────────────────────
@router.callback_query(F.data.startswith("pay:stars:"))
async def pay_stars(call: CallbackQuery, bot: Bot) -> None:
    code = call.data.split(":", 2)[2]
    plan = get_plan(code)
    if plan is None:
        await call.answer("Такой тариф не найден", show_alert=True)
        return

    months = plan.days // 30
    payment_id = await db.create_payment(
        call.from_user.id, plan.code, plan.stars, "XTR", "stars",
        months=months, devices=plan.devices,
    )
    await bot.send_invoice(
        chat_id=call.from_user.id,
        title=texts.PAY_STARS_TITLE.format(title=plan.title),
        description=texts.PAY_STARS_DESC.format(days=plan.days, devices=plan.devices),
        payload=f"order:{payment_id}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label=f"VPN {plan.title}", amount=plan.stars)],
    )
    await call.answer("Счёт отправлен 👆")


async def valid_stars_order(payload: str, tg_id: int, currency: str, amount: int):
    parts = (payload or "").split(":")
    if len(parts) != 2 or parts[0] != "order" or not parts[1].isascii() or not parts[1].isdigit():
        return None
    if len(parts[1]) > 18:
        return None
    row = await db.get_payment(int(parts[1]))
    if (row is None or row["tg_id"] != tg_id or row["currency"] != "XTR"
            or currency != "XTR" or row["amount"] != amount
            or row["method"] != "stars" or row["status"] != "pending"
            or await db.stars_payment_claimed(int(row["id"]))):
        return None
    plan = get_plan(row["plan_code"])
    if (plan is None or row["months"] != plan.days // 30
            or row["devices"] is None or normalize_devices(row["devices"]) != row["devices"]):
        return None
    return row


@router.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery) -> None:
    row = await valid_stars_order(
        query.invoice_payload, query.from_user.id, query.currency, query.total_amount
    )
    if row is None:
        await query.answer(ok=False, error_message="Счёт недействителен. Откройте тариф и создайте новый счёт.")
        return
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def on_stars_paid(message: Message, bot: Bot) -> None:
    payment = message.successful_payment
    row = await valid_stars_order(
        payment.invoice_payload, message.from_user.id, payment.currency, payment.total_amount
    )
    if row is None:
        log.warning("Оплата Stars не прошла проверку: charge_id=%s", payment.telegram_payment_charge_id)
        await message.answer("Оплата получена, но её нужно проверить. Если доступ не появился, напиши в поддержку.")
        return
    payment_id = int(row["id"])
    if not await db.claim_stars_payment(
        payment_id, message.from_user.id, payment.total_amount, payment.currency,
        payment.telegram_payment_charge_id,
    ):
        log.warning("Повторная или некорректная оплата Stars: charge_id=%s", payment.telegram_payment_charge_id)
        return

    plan = get_plan(row["plan_code"])
    try:
        _sub_id, expires, access_id = await activate_plan(
            message.from_user.id, plan, devices=int(row["devices"])
        )
        await db.set_payment_status(payment_id, "paid", payment.telegram_payment_charge_id)
    except Exception:
        log.exception("Оплата Stars %s получена, но выдача не завершена; требуется проверка", payment_id)
        await message.answer("Оплата получена, но доступ не выдан автоматически. Напиши в поддержку.")
        return

    await message.answer(
        texts.PAYMENT_DONE.format(title=plan.title, until=fmt_date(expires))
    )
    await send_access(bot, message.from_user.id, access_id)


# ── Перевод / крипта (подтверждает админ) ───────────────────
@router.callback_query(F.data.startswith("pay:manual:"))
async def pay_manual(call: CallbackQuery) -> None:
    code = call.data.split(":", 2)[2]
    plan = get_plan(code)
    if plan is None:
        await call.answer("Такой тариф не найден", show_alert=True)
        return

    await db.create_payment(call.from_user.id, plan.code, plan.price_rub, "RUB", "manual")

    crypto = (
        texts.MANUAL_CRYPTO_LINE.format(wallet=settings.crypto_wallet)
        if settings.crypto_wallet
        else ""
    )
    text = texts.MANUAL_PAY.format(
        title=plan.title,
        price=plan.price_rub,
        details=settings.manual_payment_details or "Реквизиты уточни в поддержке",
        crypto=crypto,
    )
    await edit(call, text, manual_paid(code))
    await call.answer()


@router.callback_query(F.data.startswith("pay:confirm:"))
async def pay_confirm(call: CallbackQuery, bot: Bot) -> None:
    code = call.data.split(":", 2)[2]
    plan = get_plan(code)
    payment_row = await db.latest_pending_payment(call.from_user.id, code)
    if plan is None or payment_row is None:
        await call.answer("Заявка не найдена, открой тариф заново", show_alert=True)
        return

    user = await db.get_user(call.from_user.id)
    username = user["username"] if user else None
    notification = texts.NEW_MANUAL_PAYMENT.format(
        name=user["full_name"] if user else "—",
        user_id=call.from_user.id,
        username=username or "—",
        title=plan.title,
        method="перевод" if plan.price_rub else "—",
        price=plan.price_rub,
    )
    for admin_id in settings.admin_ids:
        try:
            await bot.send_message(
                admin_id, notification, reply_markup=payment_review(int(payment_row["id"]))
            )
        except Exception:
            log.warning("Не смог отправить заявку админу %s", admin_id)

    await edit(call, texts.MANUAL_SENT, back_main())
    await call.answer("Заявка отправлена ✅")


# ── Решение админа ──────────────────────────────────────────
@router.callback_query(F.data.startswith("adm:ok:"))
async def admin_approve(call: CallbackQuery, bot: Bot) -> None:
    if not is_admin(call.from_user.id):
        await call.answer("Только для админа", show_alert=True)
        return

    payment_id = int(call.data.split(":", 2)[2])
    payment_row = await db.get_payment(payment_id)
    if payment_row is None or payment_row["method"] != "manual":
        await call.answer("Заявка не найдена", show_alert=True)
        return
    if payment_row["status"] != "pending":
        await call.answer(f"Уже обработана: {payment_row['status']}", show_alert=True)
        return

    plan = get_plan(payment_row["plan_code"])
    if plan is None:
        await call.answer("Тариф удалён из настроек", show_alert=True)
        return

    months = normalize_months(int(payment_row["months"] or plan.days // 30))
    devices = normalize_devices(int(payment_row["devices"] or plan.devices))
    plan = plan_for_months(months)

    await db.set_payment_status(payment_id, "paid")
    _sub_id, expires, access_id = await activate_plan(
        int(payment_row["tg_id"]), plan, devices=devices
    )

    try:
        await bot.send_message(
            int(payment_row["tg_id"]),
            texts.PAYMENT_DONE.format(title=plan.title, until=fmt_date(expires)),
        )
        await send_access(bot, int(payment_row["tg_id"]), access_id)
    except Exception:
        log.warning("Не смог выдать ключ пользователю %s", payment_row["tg_id"])

    await call.answer("Оплата подтверждена ✅")
    if call.message:
        try:
            await call.message.edit_text(
                f"{call.message.html_text}\n\n✅ <b>Подтверждено</b>"
            )
        except Exception:
            pass


@router.callback_query(F.data.startswith("adm:no:"))
async def admin_reject(call: CallbackQuery, bot: Bot) -> None:
    if not is_admin(call.from_user.id):
        await call.answer("Только для админа", show_alert=True)
        return

    payment_id = int(call.data.split(":", 2)[2])
    payment_row = await db.get_payment(payment_id)
    if payment_row is None or payment_row["method"] != "manual" or payment_row["status"] != "pending":
        await call.answer("Заявка уже обработана", show_alert=True)
        return

    await db.set_payment_status(payment_id, "rejected")
    try:
        await bot.send_message(
            int(payment_row["tg_id"]),
            "❌ <b>Оплата не подтверждена</b>\n\n"
            "Мы не нашли перевод. Если ты точно оплатил — напиши в поддержку, разберёмся.",
        )
    except Exception:
        log.warning("Не смог уведомить %s", payment_row["tg_id"])

    await call.answer("Отклонено")
    if call.message:
        try:
            await call.message.edit_text(f"{call.message.html_text}\n\n❌ <b>Отклонено</b>")
        except Exception:
            pass
