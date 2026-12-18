"""Настройки бота. Всё берётся из файла .env в корне проекта (см. START.md)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Читаем .env из корня проекта, а не из текущей папки: тогда бота можно
# запускать откуда угодно, настройки всё равно найдутся.
load_dotenv(BASE_DIR / ".env")
load_dotenv()


def _int(name: str, default: int = 0) -> int:
    raw = os.getenv(name, "").strip()
    return int(raw) if raw else default


def _ids(name: str) -> tuple[int, ...]:
    raw = os.getenv(name, "")
    parts = raw.replace(";", ",").split(",")
    return tuple(int(p) for p in parts if p.strip().isdigit())


def _db_path() -> str:
    raw = os.getenv("DB_PATH", "data/vpn.db").strip()
    path = Path(raw)
    return str(path if path.is_absolute() else BASE_DIR / path)


@dataclass(frozen=True)
class Settings:
    bot_token: str = os.getenv("BOT_TOKEN", "").strip()
    bot_username: str = os.getenv("BOT_USERNAME", "").strip().lstrip("@")
    admin_ids: tuple[int, ...] = _ids("ADMIN_IDS")
    support_contact: str = os.getenv("SUPPORT_CONTACT", "@your_support").strip()

    db_path: str = _db_path()

    vpn_provider: str = os.getenv("VPN_PROVIDER", "demo").strip().lower()
    demo_endpoint: str = os.getenv("DEMO_ENDPOINT", "demo.vpn.example.com:51820").strip()
    marzban_url: str = os.getenv("MARZBAN_URL", "").strip().rstrip("/")
    marzban_username: str = os.getenv("MARZBAN_USERNAME", "").strip()
    marzban_password: str = os.getenv("MARZBAN_PASSWORD", "").strip()

    manual_payment_details: str = os.getenv("MANUAL_PAYMENT_DETAILS", "").strip()
    crypto_wallet: str = os.getenv("CRYPTO_WALLET", "").strip()

    # Мини-приложение: публичный адрес (кнопка «Открыть» в Telegram) и порт сервера
    webapp_url: str = (
        os.getenv("WEBAPP_URL", "").strip().rstrip("/")
        or (
            f"https://{os.getenv('DOMAIN', '').strip().rstrip('/')}"
            if os.getenv("DOMAIN", "").strip()
            else ""
        )
    )
    web_port: int = _int("WEB_PORT", 8080)

    referral_bonus_days: int = _int("REFERRAL_BONUS_DAYS", 7)


settings = Settings()


def is_admin(user_id: int) -> bool:
    return user_id in settings.admin_ids
