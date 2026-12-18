"""Сервер мини-приложения: раздаёт index.html и API.

Цены, лимиты и проверки считаются только здесь — frontend ничего не решает.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl

from aiogram import Bot
from aiogram.types import LabeledPrice
from aiohttp import web

from bot.config import BASE_DIR, settings
from bot.db import db, parse_iso
from bot.plans import (
    MAX_DEVICES,
    TRIAL_DAYS,
    TRIAL_DEVICES,
    Plan,
    months_for_code,
    normalize_devices,
    normalize_months,
    plan_for_months,
    quote,
)
from bot.services.delivery import qr_png, send_access
from bot.services.orders import activate_plan
from bot.services.vpn import get_provider

log = logging.getLogger(__name__)

INDEX_FILE = BASE_DIR / "index.html"
ASSETS_DIR = BASE_DIR / "assets"
MSK = timezone(timedelta(hours=3))

TRIAL_PLAN = Plan(
    code="trial",
    title="Пробный период",
    days=TRIAL_DAYS,
    devices=TRIAL_DEVICES,
    price_rub=0,
    stars=0,
    emoji="🎁",
)


def parse_init_data(init_data: str) -> dict | None:
    """Проверяет подпись Telegram initData и возвращает данные пользователя."""
    if not init_data or len(init_data) > 16384 or not settings.bot_token:
        return None
    try:
        fields = parse_qsl(init_data, keep_blank_values=True, max_num_fields=100)
        pairs = dict(fields)
        if len(pairs) != len(fields):
            return None
        auth_date = int(pairs.get("auth_date", ""))
        age = datetime.now(timezone.utc).timestamp() - auth_date
        if age < -30 or age > 86400:
            return None
    except (ValueError, TypeError):
        return None

    given_hash = pairs.pop("hash", None)
    if not given_hash or len(given_hash) != 64 or any(c not in "0123456789abcdef" for c in given_hash):
        return None

    check_string = "\n".join(f"{key}={value}" for key, value in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", settings.bot_token.encode(), hashlib.sha256).digest()
    calculated = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()

    if not hmac.compare_digest(calculated, given_hash):
        return None

    try:
        user = json.loads(pairs.get("user") or "null")
    except (ValueError, TypeError):
        return None
    if not isinstance(user, dict) or type(user.get("id")) is not int or user["id"] <= 0:
        return None
    return user


def fmt_date(value, with_time: bool = False) -> str:
    moment = parse_iso(value) if isinstance(value, str) else value
    pattern = "%d.%m.%Y %H:%M" if with_time else "%d.%m.%Y"
    return moment.astimezone(MSK).strftime(pattern)


def days_left(iso: str) -> int:
    delta = parse_iso(iso) - datetime.now(timezone.utc)
    return max(0, delta.days + (1 if delta.seconds > 0 else 0))


async def build_payload(tg_id: int, bot_username: str) -> dict:
    user = await db.get_user(tg_id)
    sub = await db.active_subscription(tg_id)
    keys = await db.list_accesses(tg_id)
    events = await db.list_events(tg_id, 8)
    provider = get_provider()
    online = await provider.health()

    payload: dict = {
        "user": {
            "id": tg_id,
            "name": (user["full_name"] if user else None) or "друг",
            "username": user["username"] if user else None,
        },
        "ref_link": f"https://t.me/{bot_username}?start=ref{tg_id}" if bot_username else "",
        "trial_used": bool(user["trial_used"]) if user else False,
        "subscription": None,
        "devices": [
            {
                "id": int(k["id"]),
                "name": k["label"],
                "platform": (k["platform"] if "platform" in k.keys() else None) or "—",
                "created": fmt_date(k["created_at"]),
            }
            for k in keys
        ],
        "events": [
            {"kind": e["kind"], "text": e["text"], "at": fmt_date(e["created_at"], True)}
            for e in events
        ],
        "infra": {
            "provider": provider.name,
            "online": online,
            "checked_at": fmt_date(datetime.now(timezone.utc), True),
            "max_devices": MAX_DEVICES,
        },
        "rewards": {
            "invited": await db.count_referrals(tg_id),
            "bonus_days": settings.referral_bonus_days,
        },
    }

    if sub is not None:
        limit = int(sub["devices"])
        payload["subscription"] = {
            "active": True,
            "until": fmt_date(sub["expires_at"]),
            "days": days_left(sub["expires_at"]),
            "devices": len(keys),
            "devices_max": limit,
            "slots_free": max(0, limit - len(keys)),
            "months": months_for_code(sub["plan_code"]),
        }

    partner = await db.partner_for(tg_id)
    payload["partner"] = (
        {"status": partner["status"], "platform": partner["platform"]}
        if partner is not None
        else None
    )
    return payload


async def run_diagnostics(tg_id: int) -> dict:
    """Реальные проверки: подписка, срок, лимит, панель, ссылка."""
    checks: list[dict] = []
    sub = await db.active_subscription(tg_id)
    keys = await db.list_accesses(tg_id)
    provider = get_provider()

    if sub is None:
        checks.append({
            "id": "sub",
            "title": "Подписка",
            "status": "fail",
            "hint": "Активной подписки нет, поэтому ключ не выдан.",
            "action": "Открыть тарифы",
            "action_view": "buy",
        })
    else:
        left = days_left(sub["expires_at"])
        checks.append({
            "id": "sub",
            "title": "Подписка активна",
            "status": "ok" if left > 0 else "fail",
            "hint": f"Осталось {left} дн., до {fmt_date(sub['expires_at'])}.",
            "action": "",
            "action_view": "",
        })
        soon = 0 < left <= 4
        checks.append({
            "id": "term",
            "title": "Срок действия",
            "status": "warn" if soon else "ok",
            "hint": "Скоро закончится — продлите, чтобы VPN не отключился." if soon else "Срок в порядке.",
            "action": "Продлить" if soon else "",
            "action_view": "buy" if soon else "",
        })

        limit = int(sub["devices"])
        used = len(keys)
        full = used >= limit
        checks.append({
            "id": "slots",
            "title": "Лимит устройств",
            "status": "fail" if full else "ok",
            "hint": f"Занято {used} из {limit}.",
            "action": "Удалить лишнее устройство" if full else "",
            "action_view": "network" if full else "",
        })

    checks.append({
        "id": "api",
        "title": "API бота",
        "status": "ok",
        "hint": "Мини-приложение получило ответ от сервера.",
        "action": "",
        "action_view": "",
    })

    online = await provider.health()
    if online is None:
        checks.append({
            "id": "panel",
            "title": "VPN-панель",
            "status": "warn",
            "hint": "Демо-режим: реальная панель не подключена, ключи не работают.",
            "action": "Как подключить панель",
            "action_view": "help",
        })
    else:
        checks.append({
            "id": "panel",
            "title": "VPN-панель",
            "status": "ok" if online else "fail",
            "hint": "Панель отвечает." if online else "Панель не отвечает. Проверьте сервер.",
            "action": "" if online else "Написать в поддержку",
            "action_view": "" if online else "help",
        })

    link_ok = bool(keys) and str(keys[0]["config"]).startswith("http")
    checks.append({
        "id": "link",
        "title": "Ссылка подписки",
        "status": "ok" if link_ok else "warn",
        "hint": "Ссылка готова к импорту." if link_ok else "Ссылки нет или это демо-ключ.",
        "action": "" if link_ok else "Открыть ключ",
        "action_view": "" if link_ok else "network",
    })

    statuses = {c["status"] for c in checks}
    summary = "fail" if "fail" in statuses else "warn" if "warn" in statuses else "ok"
    return {"checks": checks, "summary": summary}


async def start_web(bot: Bot):
    me = await bot.me()
    bot_username = me.username or ""

    async def authed(request: web.Request) -> dict | None:
        init_data = request.headers.get("X-Init-Data") or request.query.get("init_data") or ""
        if not init_data:
            return None
        user = parse_init_data(init_data)
        if not user or "id" not in user:
            return None
        return user

    async def body(request: web.Request) -> dict:
        try:
            data = await request.json()
            return data if isinstance(data, dict) else {}
        except (ValueError, TypeError):
            return {}

    async def index(request: web.Request) -> web.StreamResponse:
        return web.FileResponse(INDEX_FILE)

    async def api_me(request: web.Request) -> web.StreamResponse:
        user = await authed(request)
        if user is None:
            return web.json_response({"error": "unauthorized"}, status=401)
        await db.ensure_user(user.get("id"), user.get("username"), user.get("first_name"))
        return web.json_response(await build_payload(int(user["id"]), bot_username))

    async def api_price(request: web.Request) -> web.StreamResponse:
        data = await body(request)
        return web.json_response(
            quote(int(data.get("months", 1) or 1), int(data.get("devices", 1) or 1))
        )

    async def api_trial(request: web.Request) -> web.StreamResponse:
        user = await authed(request)
        if user is None:
            return web.json_response({"error": "unauthorized"}, status=401)

        tg_id = int(user["id"])
        await db.ensure_user(tg_id, user.get("username"), user.get("first_name"))
        row = await db.get_user(tg_id)
        if row is not None and row["trial_used"]:
            return web.json_response({"error": "trial_used"}, status=409)

        await db.mark_trial_used(tg_id)
        await activate_plan(tg_id, TRIAL_PLAN, paid=False)
        return web.json_response(await build_payload(tg_id, bot_username))

    async def api_invoice(request: web.Request) -> web.StreamResponse:
        user = await authed(request)
        if user is None:
            return web.json_response({"error": "unauthorized"}, status=401)

        data = await body(request)
        months = normalize_months(int(data.get("months", 1) or 1))
        devices = normalize_devices(int(data.get("devices", 1) or 1))
        q = quote(months, devices)
        plan = plan_for_months(months)

        payment_id = await db.create_payment(
            int(user["id"]), plan.code, q["stars"], "XTR", "stars",
            months=months, devices=devices,
        )
        link = await bot.create_invoice_link(
            title=f"OBSIDIAN VPN · {plan.title}",
            description=f"Подписка на {months * 30} дней · до {devices} устройств",
            payload=f"order:{payment_id}",
            provider_token="",
            currency="XTR",
            prices=[LabeledPrice(label=f"VPN {plan.title}", amount=q["stars"])],
        )
        return web.json_response({"link": link, **q})

    async def api_delete_device(request: web.Request) -> web.StreamResponse:
        user = await authed(request)
        if user is None:
            return web.json_response({"error": "unauthorized"}, status=401)

        data = await body(request)
        access_id = int(data.get("access_id", 0) or 0)
        if not await db.delete_access(access_id, int(user["id"])):
            return web.json_response({"error": "not_found"}, status=404)
        return web.json_response(await build_payload(int(user["id"]), bot_username))

    async def api_diagnostics(request: web.Request) -> web.StreamResponse:
        user = await authed(request)
        if user is None:
            return web.json_response({"error": "unauthorized"}, status=401)
        return web.json_response(await run_diagnostics(int(user["id"])))

    async def api_ticket(request: web.Request) -> web.StreamResponse:
        user = await authed(request)
        if user is None:
            return web.json_response({"error": "unauthorized"}, status=401)

        data = await body(request)
        category = str(data.get("category", "Другое"))[:40]
        text = str(data.get("text", "")).strip()[:1500]
        if len(text) < 5:
            return web.json_response({"error": "short_text"}, status=400)

        tg_id = int(user["id"])
        ticket = await db.add_ticket(tg_id, category, text)
        for admin_id in settings.admin_ids:
            try:
                await bot.send_message(
                    admin_id,
                    f"🎫 <b>Обращение {ticket['number']}</b>\n"
                    f"Тема: {category}\n\n{text}\n\n"
                    f"Ответить: /ticket {ticket['number']} <текст>",
                )
            except Exception:
                pass
        return web.json_response(ticket)

    async def api_tickets(request: web.Request) -> web.StreamResponse:
        user = await authed(request)
        if user is None:
            return web.json_response({"error": "unauthorized"}, status=401)

        rows = await db.list_tickets(int(user["id"]))
        return web.json_response({
            "tickets": [
                {
                    "number": r["number"],
                    "category": r["category"],
                    "status": r["status"],
                    "created": fmt_date(r["created_at"], True),
                }
                for r in rows
            ]
        })

    async def api_partner(request: web.Request) -> web.StreamResponse:
        user = await authed(request)
        if user is None:
            return web.json_response({"error": "unauthorized"}, status=401)

        data = await body(request)
        platform = str(data.get("platform", ""))[:40]
        link = str(data.get("link", "")).strip()[:200]
        comment = str(data.get("comment", "")).strip()[:500]
        audience = int(data.get("audience", 0) or 0)

        if not platform or not link or audience < 100:
            return web.json_response({"error": "bad_form"}, status=400)

        tg_id = int(user["id"])
        partner = await db.add_partner(tg_id, platform, audience, link, comment)
        for admin_id in settings.admin_ids:
            try:
                await bot.send_message(
                    admin_id,
                    "🤝 <b>Заявка в OBSIDIAN PARTNERS</b>\n"
                    f"Пользователь: <code>{tg_id}</code>\n"
                    f"Площадка: {platform}\nАудитория: {audience}\n{link}\n\n{comment}",
                )
            except Exception:
                pass
        return web.json_response(partner)

    async def api_send_qr(request: web.Request) -> web.StreamResponse:
        user = await authed(request)
        if user is None:
            return web.json_response({"error": "unauthorized"}, status=401)

        tg_id = int(user["id"])
        keys = await db.list_accesses(tg_id)
        if not keys:
            return web.json_response({"error": "no_keys"}, status=404)

        await send_access(bot, tg_id, int(keys[0]["id"]))
        return web.json_response({"ok": True})

    async def api_qr(request: web.Request) -> web.StreamResponse:
        user = await authed(request)
        if user is None:
            return web.Response(status=401)

        access_id = request.query.get("access_id", "")
        if not access_id.isdigit():
            return web.Response(status=400)

        access = await db.get_access(int(access_id), int(user["id"]))
        if access is None:
            return web.Response(status=404)

        png = qr_png(access["config"])
        if png is None:
            return web.Response(status=501)

        return web.Response(body=png.getvalue(), content_type="image/png")

    app = web.Application(client_max_size=512 * 1024)
    app.router.add_get("/", index)
    app.router.add_get("/index.html", index)
    app.router.add_post("/api/me", api_me)
    app.router.add_post("/api/price", api_price)
    app.router.add_post("/api/trial", api_trial)
    app.router.add_post("/api/invoice", api_invoice)
    app.router.add_post("/api/devices/delete", api_delete_device)
    app.router.add_post("/api/diagnostics", api_diagnostics)
    app.router.add_post("/api/ticket", api_ticket)
    app.router.add_post("/api/tickets", api_tickets)
    app.router.add_post("/api/partner", api_partner)
    app.router.add_post("/api/send-qr", api_send_qr)
    app.router.add_get("/api/qr", api_qr)

    if ASSETS_DIR.is_dir():
        app.router.add_static("/assets/", ASSETS_DIR, show_index=False)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", settings.web_port)
    await site.start()
    log.info("Мини-приложение: %s (порт %s)", settings.webapp_url or "локально", settings.web_port)
    return runner
