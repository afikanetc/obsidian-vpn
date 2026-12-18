"""VPN-провайдеры: demo (без сервера) и marzban (реальный VLESS).

Как подключить настоящий VPN:
1. Подними панель Marzban на своём сервере (см. README).
2. В .env поставь VPN_PROVIDER=marzban и заполни MARZBAN_URL / логин / пароль.
3. Перезапусти бота — новые ключи будут уже настоящими.
"""

from __future__ import annotations

import base64
import os
import secrets
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass

import aiohttp

from bot.config import settings


@dataclass
class Access:
    """Готовый доступ: подпись для меню + текст конфига (или ссылка-подписка)."""

    label: str
    config: str


class VpnProvider(ABC):
    name: str = "base"

    @abstractmethod
    async def create_access(self, tg_id: int, devices: int, days: int) -> Access:
        """Создаёт доступ к VPN для пользователя."""

    async def health(self) -> bool | None:
        """True — панель отвечает, False — нет, None — проверить нельзя (демо)."""
        return None


class DemoVpnProvider(VpnProvider):
    """Никакого сервера не нужно: генерирует правдоподобный конфиг WireGuard.

    Такой ключ не подключается к интернету — он нужен, чтобы ты видел,
    как работает меню, оплата и выдача ключей.
    """

    name = "demo"

    async def create_access(self, tg_id: int, devices: int, days: int) -> Access:
        private_key = base64.b64encode(secrets.token_bytes(32)).decode()
        server_key = base64.b64encode(os.urandom(32)).decode()
        address = f"10.8.{tg_id % 200}.{(tg_id * 7) % 250 + 2}"

        config = (
            "[Interface]\n"
            f"PrivateKey = {private_key}\n"
            f"Address = {address}/32\n"
            "DNS = 1.1.1.1, 8.8.8.8\n"
            "MTU = 1420\n"
            "\n"
            "[Peer]\n"
            f"PublicKey = {server_key}\n"
            f"Endpoint = {settings.demo_endpoint}\n"
            "AllowedIPs = 0.0.0.0/0, ::/0\n"
            "PersistentKeepalive = 25\n"
            "\n"
            "# ДЕМО-КОНФИГ · не подключается к сети\n"
            f"# Пользователь: {tg_id}\n"
        )
        return Access(label=f"ДЕМО · устройство {tg_id % 1000}", config=config)


class MarzbanProvider(VpnProvider):
    """Настоящий VPN через панель Marzban (Xray / VLESS Reality)."""

    name = "marzban"

    def __init__(self) -> None:
        if not (settings.marzban_url and settings.marzban_username and settings.marzban_password):
            raise RuntimeError(
                "VPN_PROVIDER=marzban, но MARZBAN_URL / MARZBAN_USERNAME / MARZBAN_PASSWORD не заданы в .env"
            )

    async def _token(self, session: aiohttp.ClientSession) -> str:
        url = f"{settings.marzban_url}/api/admin/token"
        data = {
            "username": settings.marzban_username,
            "password": settings.marzban_password,
        }
        async with session.post(url, data=data, timeout=aiohttp.ClientTimeout(total=20)) as resp:
            if resp.status >= 400:
                raise RuntimeError(f"Marzban: не удалось авторизоваться ({resp.status})")
            payload = await resp.json()
            return payload["access_token"]

    async def create_access(self, tg_id: int, devices: int, days: int) -> Access:
        username = f"u{tg_id}"
        expire = int(time.time()) + days * 86400
        headers: dict[str, str] = {}
        body = {
            "username": username,
            "proxies": {"vless": {}},
            "expire": expire,
            "data_limit": 0,
            "data_limit_reset_strategy": "no_reset",
            "status": "active",
        }

        async with aiohttp.ClientSession() as session:
            token = await self._token(session)
            headers["Authorization"] = f"Bearer {token}"
            url = f"{settings.marzban_url}/api/user"

            subscription_url = ""
            async with session.post(url, json=body, headers=headers, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                if resp.status == 409:
                    # пользователь уже есть — продлеваем ему срок
                    async with session.get(
                        f"{url}/{username}", headers=headers, timeout=aiohttp.ClientTimeout(total=20)
                    ) as get_resp:
                        current = await get_resp.json() if get_resp.status < 400 else {}
                    patch = {"expire": expire, "status": "active"}
                    async with session.put(
                        f"{url}/{username}", json=patch, headers=headers,
                        timeout=aiohttp.ClientTimeout(total=20),
                    ) as put_resp:
                        updated = await put_resp.json() if put_resp.status < 400 else current
                    subscription_url = updated.get("subscription_url", "")
                elif resp.status >= 400:
                    text = await resp.text()
                    raise RuntimeError(f"Marzban: ошибка создания пользователя ({resp.status}): {text[:200]}")
                else:
                    created = await resp.json()
                    subscription_url = created.get("subscription_url", "")

        if subscription_url.startswith("/"):
            subscription_url = f"{settings.marzban_url}{subscription_url}"
        if not subscription_url:
            raise RuntimeError("Marzban: панель не вернула ссылку подписки")

        return Access(label=f"VLESS · {username}", config=subscription_url)


    async def health(self) -> bool | None:
        """Реальная проверка: отвечает ли панель."""
        try:
            async with aiohttp.ClientSession() as session:
                token = await self._token(session)
                async with session.get(
                    f"{settings.marzban_url}/api/system",
                    headers={"Authorization": f"Bearer {token}"},
                    timeout=aiohttp.ClientTimeout(total=8),
                ) as resp:
                    return resp.status < 500
        except Exception:
            return False


_provider: VpnProvider | None = None


def get_provider() -> VpnProvider:
    """Создаёт провайдера один раз и переиспользует."""
    global _provider
    if _provider is None:
        if settings.vpn_provider == "marzban":
            _provider = MarzbanProvider()
        else:
            _provider = DemoVpnProvider()
    return _provider
