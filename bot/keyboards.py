"""Все inline-клавиатуры бота."""

from __future__ import annotations

from typing import Sequence

from aiogram.types import InlineKeyboardMarkup, WebAppInfo
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.plans import PLANS, PLAN_ORDER


CHANNEL_URL = "https://t.me/+6LYQmaMye_BlZWZi"


def main_menu(is_admin: bool = False, has_sub: bool = False, webapp_url: str = "") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if webapp_url:
        kb.button(text="Открыть OBSIDIAN VPN", web_app=WebAppInfo(url=webapp_url))
    kb.button(
        text="💳 Продлить подписку" if has_sub else "💳 Оплатить подписку",
        callback_data="buy",
    )
    kb.button(text="🔑 Мои ключи", callback_data="keys")
    kb.button(text="👥 Рефералы", callback_data="ref")
    kb.button(text="🎁 Пробный период", callback_data="trial")
    kb.button(text="💬 Поддержка", callback_data="support")
    kb.button(text="📣 OBSIDIAN КАНАЛ", url=CHANNEL_URL)
    kb.button(text="ℹ️ О сервисе", callback_data="about")
    if is_admin:
        kb.button(text="🛡 Админка", callback_data="admin")
    rows = ([1] if webapp_url else []) + [1, 1, 2, 2, 1] + ([1] if is_admin else [])
    kb.adjust(*rows)
    return kb.as_markup()


def plans_menu() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for code in PLAN_ORDER:
        plan = PLANS[code]
        kb.button(
            text=f"{plan.emoji} {plan.title} — {plan.price_rub} ₽",
            callback_data=f"plan:{code}",
        )
    kb.button(text="⬅️ Назад", callback_data="menu")
    kb.adjust(1)
    return kb.as_markup()


def plan_card(code: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="⭐ Оплатить Stars", callback_data=f"pay:stars:{code}")
    kb.button(text="💳 Перевод / крипта", callback_data=f"pay:manual:{code}")
    kb.button(text="⬅️ К тарифам", callback_data="buy")
    kb.adjust(1)
    return kb.as_markup()


def manual_paid(code: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Я оплатил", callback_data=f"pay:confirm:{code}")
    kb.button(text="⬅️ Назад", callback_data=f"plan:{code}")
    kb.adjust(1)
    return kb.as_markup()


def keys_list(accesses: Sequence[tuple[int, str]]) -> InlineKeyboardMarkup:
    """accesses: [(id, label), ...]"""
    kb = InlineKeyboardBuilder()
    for access_id, label in accesses:
        kb.button(text=f"🔑 {label}", callback_data=f"key:{access_id}")
    kb.button(text="🛒 Купить / продлить", callback_data="buy")
    kb.button(text="⬅️ В меню", callback_data="menu")
    kb.adjust(1)
    return kb.as_markup()


def key_actions(access_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="📄 Показать конфиг", callback_data=f"keycfg:{access_id}")
    kb.button(text="🔄 Прислать QR ещё раз", callback_data=f"keyqr:{access_id}")
    kb.button(text="⬅️ К ключам", callback_data="keys")
    kb.adjust(1)
    return kb.as_markup()


def payment_review(payment_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Подтвердить", callback_data=f"adm:ok:{payment_id}")
    kb.button(text="❌ Отклонить", callback_data=f"adm:no:{payment_id}")
    kb.adjust(2)
    return kb.as_markup()


def admin_menu() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="📣 Рассылка", callback_data="adm:broadcast")
    kb.button(text="🔄 Обновить", callback_data="admin")
    kb.button(text="⬅️ В меню", callback_data="menu")
    kb.adjust(2, 1)
    return kb.as_markup()


def broadcast_confirm() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="🚀 Отправить всем", callback_data="adm:bcast_go")
    kb.button(text="✖️ Отмена", callback_data="admin")
    kb.adjust(1)
    return kb.as_markup()


def back_main() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="⬅️ В меню", callback_data="menu")
    return kb.as_markup()


def support_kb(username: str, has_username: bool) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if has_username:
        kb.button(text="💬 Написать админу", url=f"https://t.me/{username}")
    kb.button(text="🛒 Купить подписку", callback_data="buy")
    kb.button(text="⬅️ В меню", callback_data="menu")
    kb.adjust(1)
    return kb.as_markup()


def about_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="🛒 Тарифы", callback_data="buy")
    kb.button(text="🎁 Пробный период", callback_data="trial")
    kb.button(text="⬅️ В меню", callback_data="menu")
    kb.adjust(2, 1)
    return kb.as_markup()
