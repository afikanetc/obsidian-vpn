"""Красивая выдача ключа: текст конфига + QR-код картинкой."""

from __future__ import annotations

import logging
from html import escape
from io import BytesIO

from aiogram import Bot
from aiogram.types import BufferedInputFile

from bot.db import db, parse_iso
from bot.texts import DIVIDER

log = logging.getLogger(__name__)

try:  # qrcode не обязателен: без него бот просто пришлёт текст
    import qrcode  # type: ignore
except Exception:  # pragma: no cover
    qrcode = None  # type: ignore


def qr_png(data: str) -> BytesIO | None:
    if qrcode is None:
        return None
    img = qrcode.make(data)
    buf = BytesIO()
    buf.name = "vpn-qr.png"
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


def msk(value: str) -> str:
    from datetime import timedelta, timezone

    return parse_iso(value).astimezone(timezone(timedelta(hours=3))).strftime("%d.%m.%Y %H:%M")


async def send_access(bot: Bot, chat_id: int, access_id: int, title: str = "🔑 <b>Твой ключ</b>") -> bool:
    """Отправляет ключ: QR картинкой, затем текст конфига под спойлер-кнопкой."""
    access = await db.get_access(access_id, chat_id)
    if access is None:
        return False

    config = access["config"]
    sub = await db.active_subscription(chat_id)
    until = msk(sub["expires_at"]) if sub is not None else "—"

    caption = (
        f"{title}\n"
        f"{DIVIDER}\n\n"
        f"🏷 {escape(access['label'])}\n"
        f"📅 Активен до: <b>{until}</b>\n\n"
        "Открой приложение (WireGuard / Hiddify) и импортируй QR-код "
        "или ссылку ниже 👇"
    )

    photo = qr_png(config)
    if photo is not None:
        try:
            await bot.send_photo(
                chat_id,
                BufferedInputFile(photo.getvalue(), filename="vpn-qr.png"),
                caption=caption,
            )
            return True
        except Exception:
            log.warning("Не удалось отправить QR, отправляю текстом", exc_info=True)

    await bot.send_message(chat_id, caption)
    return True


async def send_config_text(bot: Bot, chat_id: int, access_id: int) -> None:
    access = await db.get_access(access_id, chat_id)
    if access is None:
        await bot.send_message(chat_id, "Ключ не найден. Открой «Мои ключи» заново.")
        return

    await bot.send_message(
        chat_id,
        "📄 <b>Конфиг</b>\n"
        f"{DIVIDER}\n"
        "Нажми на текст, чтобы скопировать целиком:\n\n"
        f"<pre>{escape(access['config'])}</pre>",
    )
