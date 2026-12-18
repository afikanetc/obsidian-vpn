"""Вся работа с базой данных (SQLite). Одна табличка на каждую сущность."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any

import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    tg_id            INTEGER PRIMARY KEY,
    username         TEXT,
    full_name        TEXT,
    created_at       TEXT NOT NULL,
    trial_used       INTEGER NOT NULL DEFAULT 0,
    referrer_id      INTEGER,
    referrer_rewarded INTEGER NOT NULL DEFAULT 0,
    is_blocked       INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS subscriptions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tg_id       INTEGER NOT NULL,
    plan_code   TEXT NOT NULL,
    devices     INTEGER NOT NULL DEFAULT 1,
    started_at  TEXT NOT NULL,
    expires_at  TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'active'
);

CREATE INDEX IF NOT EXISTS idx_subs_user ON subscriptions(tg_id, expires_at);

CREATE TABLE IF NOT EXISTS accesses (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    tg_id           INTEGER NOT NULL,
    subscription_id INTEGER NOT NULL,
    provider        TEXT NOT NULL,
    label           TEXT NOT NULL,
    config          TEXT NOT NULL,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS payments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tg_id       INTEGER NOT NULL,
    plan_code   TEXT NOT NULL,
    amount      INTEGER NOT NULL,
    currency    TEXT NOT NULL,
    method      TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'pending',
    charge_id   TEXT,
    months      INTEGER,
    devices     INTEGER,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS stars_payment_claims (
    charge_id TEXT PRIMARY KEY,
    payment_id INTEGER NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tg_id       INTEGER NOT NULL,
    kind        TEXT NOT NULL,
    text        TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_events_user ON events(tg_id, id);

CREATE TABLE IF NOT EXISTS tickets (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tg_id       INTEGER NOT NULL,
    number      TEXT NOT NULL,
    category    TEXT NOT NULL,
    text        TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'open',
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS partners (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tg_id       INTEGER NOT NULL,
    platform    TEXT NOT NULL,
    audience    INTEGER NOT NULL,
    link        TEXT NOT NULL,
    comment     TEXT,
    status      TEXT NOT NULL DEFAULT 'pending',
    created_at  TEXT NOT NULL
);
"""


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def to_iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


def parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value)


class Database:
    def __init__(self) -> None:
        self._conn: aiosqlite.Connection | None = None

    # ── соединение ──────────────────────────────────────────
    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("База данных ещё не подключена: вызови db.connect()")
        return self._conn

    async def connect(self, path: str) -> None:
        folder = os.path.dirname(path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        self._conn = await aiosqlite.connect(path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.executescript(SCHEMA)

        # мягкие миграции: старые базы продолжают работать
        for sql in (
            "ALTER TABLE accesses ADD COLUMN platform TEXT",
            "ALTER TABLE payments ADD COLUMN months INTEGER",
            "ALTER TABLE payments ADD COLUMN devices INTEGER",
        ):
            try:
                await self._conn.execute(sql)
            except Exception:
                pass

        await self._conn.commit()

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    # ── низкий уровень ──────────────────────────────────────
    async def _fetchone(self, sql: str, params: tuple[Any, ...] = ()) -> aiosqlite.Row | None:
        cur = await self.conn.execute(sql, params)
        try:
            return await cur.fetchone()
        finally:
            await cur.close()

    async def _fetchall(self, sql: str, params: tuple[Any, ...] = ()) -> list[aiosqlite.Row]:
        cur = await self.conn.execute(sql, params)
        try:
            return list(await cur.fetchall())
        finally:
            await cur.close()

    async def _execute(self, sql: str, params: tuple[Any, ...] = ()) -> int:
        cur = await self.conn.execute(sql, params)
        await self.conn.commit()
        last_id = cur.lastrowid or 0
        await cur.close()
        return last_id

    # ── пользователи ────────────────────────────────────────
    async def ensure_user(
        self,
        tg_id: int,
        username: str | None,
        full_name: str | None,
        referrer_id: int | None = None,
    ) -> aiosqlite.Row:
        existing = await self.get_user(tg_id)
        if existing is not None:
            await self._execute(
                "UPDATE users SET username = ?, full_name = ? WHERE tg_id = ?",
                (username, full_name, tg_id),
            )
            return await self.get_user(tg_id)  # type: ignore[return-value]

        real_ref = None
        if referrer_id and referrer_id != tg_id:
            if await self.get_user(referrer_id) is not None:
                real_ref = referrer_id

        await self._execute(
            "INSERT INTO users (tg_id, username, full_name, created_at, referrer_id) "
            "VALUES (?, ?, ?, ?, ?)",
            (tg_id, username, full_name, to_iso(utcnow()), real_ref),
        )
        return await self.get_user(tg_id)  # type: ignore[return-value]

    async def get_user(self, tg_id: int) -> aiosqlite.Row | None:
        return await self._fetchone("SELECT * FROM users WHERE tg_id = ?", (tg_id,))

    async def set_blocked(self, tg_id: int, blocked: bool) -> None:
        await self._execute("UPDATE users SET is_blocked = ? WHERE tg_id = ?", (int(blocked), tg_id))

    async def mark_trial_used(self, tg_id: int) -> None:
        await self._execute("UPDATE users SET trial_used = 1 WHERE tg_id = ?", (tg_id,))

    async def mark_referrer_rewarded(self, tg_id: int) -> None:
        await self._execute("UPDATE users SET referrer_rewarded = 1 WHERE tg_id = ?", (tg_id,))

    async def update_username(self, tg_id: int, username: str | None, full_name: str | None) -> None:
        await self._execute(
            "UPDATE users SET username = ?, full_name = ? WHERE tg_id = ?",
            (username, full_name, tg_id),
        )

    async def count_referrals(self, tg_id: int) -> int:
        row = await self._fetchone("SELECT COUNT(*) AS c FROM users WHERE referrer_id = ?", (tg_id,))
        return int(row["c"]) if row else 0

    async def all_user_ids(self) -> list[int]:
        rows = await self._fetchall("SELECT tg_id FROM users WHERE is_blocked = 0")
        return [int(r["tg_id"]) for r in rows]

    # ── подписки ────────────────────────────────────────────
    async def active_subscription(self, tg_id: int):
        return await self._fetchone(
            "SELECT * FROM subscriptions WHERE tg_id = ? AND expires_at > ? "
            "ORDER BY expires_at DESC LIMIT 1",
            (tg_id, to_iso(utcnow())),
        )

    async def last_subscription(self, tg_id: int):
        return await self._fetchone(
            "SELECT * FROM subscriptions WHERE tg_id = ? ORDER BY expires_at DESC LIMIT 1",
            (tg_id,),
        )

    async def activate_subscription(
        self, tg_id: int, plan_code: str, days: int, devices: int
    ) -> tuple[int, datetime]:
        """Продлевает текущую подписку или создаёт новую. Возвращает (id, дата окончания)."""
        now = utcnow()
        current = await self.active_subscription(tg_id)

        if current is not None:
            expires = parse_iso(current["expires_at"]) + timedelta(days=days)
            devices = max(devices, int(current["devices"]))
            await self._execute(
                "UPDATE subscriptions SET expires_at = ?, devices = ?, plan_code = ?, status = 'active' "
                "WHERE id = ?",
                (to_iso(expires), devices, plan_code, current["id"]),
            )
            return int(current["id"]), expires

        expires = now + timedelta(days=days)
        sub_id = await self._execute(
            "INSERT INTO subscriptions (tg_id, plan_code, devices, started_at, expires_at, status) "
            "VALUES (?, ?, ?, ?, ?, 'active')",
            (tg_id, plan_code, devices, to_iso(now), to_iso(expires)),
        )
        return sub_id, expires

    async def extend_subscription(self, tg_id: int, days: int) -> datetime | None:
        """Просто добавляет дни (бонус за друга)."""
        sub = await self.active_subscription(tg_id)
        if sub is None:
            return None
        expires = parse_iso(sub["expires_at"]) + timedelta(days=days)
        await self._execute(
            "UPDATE subscriptions SET expires_at = ? WHERE id = ?",
            (to_iso(expires), sub["id"]),
        )
        return expires

    # ── конфиги / ключи ─────────────────────────────────────
    async def add_access(
        self, tg_id: int, subscription_id: int, provider: str, label: str, config: str
    ) -> int:
        return await self._execute(
            "INSERT INTO accesses (tg_id, subscription_id, provider, label, config, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (tg_id, subscription_id, provider, label, config, to_iso(utcnow())),
        )

    async def list_accesses(self, tg_id: int) -> list[aiosqlite.Row]:
        return await self._fetchall(
            "SELECT * FROM accesses WHERE tg_id = ? ORDER BY id DESC", (tg_id,)
        )

    async def get_access(self, access_id: int, tg_id: int):
        return await self._fetchone(
            "SELECT * FROM accesses WHERE id = ? AND tg_id = ?", (access_id, tg_id)
        )

    # ── платежи ─────────────────────────────────────────────
    async def create_payment(
        self,
        tg_id: int,
        plan_code: str,
        amount: int,
        currency: str,
        method: str,
        months: int | None = None,
        devices: int | None = None,
    ) -> int:
        return await self._execute(
            "INSERT INTO payments (tg_id, plan_code, amount, currency, method, months, devices, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?)",
            (tg_id, plan_code, amount, currency, method, months, devices, to_iso(utcnow())),
        )

    async def claim_stars_payment(
        self, payment_id: int, tg_id: int, amount: int, currency: str, charge_id: str
    ) -> bool:
        """Атомарно резервирует платёж; повторная выдача доступа запрещена."""
        if not charge_id:
            return False
        cur = await self.conn.execute(
            "INSERT OR IGNORE INTO stars_payment_claims (charge_id, payment_id) "
            "SELECT ?, id FROM payments WHERE id = ? AND tg_id = ? AND amount = ? "
            "AND currency = ? AND currency = 'XTR' AND method = 'stars' AND status = 'pending' "
            "AND NOT EXISTS (SELECT 1 FROM payments WHERE charge_id = ?)",
            (charge_id, payment_id, tg_id, amount, currency, charge_id),
        )
        claimed = cur.rowcount == 1
        await cur.close()
        await self.conn.commit()
        return claimed

    async def stars_payment_claimed(self, payment_id: int) -> bool:
        row = await self._fetchone(
            "SELECT 1 FROM stars_payment_claims WHERE payment_id = ?", (payment_id,)
        )
        return row is not None

    async def get_payment(self, payment_id: int):
        return await self._fetchone("SELECT * FROM payments WHERE id = ?", (payment_id,))

    async def latest_pending_payment(self, tg_id: int, plan_code: str):
        return await self._fetchone(
            "SELECT * FROM payments WHERE tg_id = ? AND plan_code = ? AND status = 'pending' AND method = 'manual' "
            "ORDER BY id DESC LIMIT 1",
            (tg_id, plan_code),
        )

    async def set_payment_status(self, payment_id: int, status: str, charge_id: str | None = None) -> None:
        await self._execute(
            "UPDATE payments SET status = ?, charge_id = COALESCE(?, charge_id) WHERE id = ?",
            (status, charge_id, payment_id),
        )

    async def add_access(
        self,
        tg_id: int,
        subscription_id: int,
        provider: str,
        label: str,
        config: str,
        platform: str | None = None,
    ) -> int:
        return await self._execute(
            "INSERT INTO accesses (tg_id, subscription_id, provider, label, config, platform, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (tg_id, subscription_id, provider, label, config, platform, to_iso(utcnow())),
        )

    async def delete_access(self, access_id: int, tg_id: int) -> bool:
        if await self.get_access(access_id, tg_id) is None:
            return False
        await self._execute(
            "DELETE FROM accesses WHERE id = ? AND tg_id = ?", (access_id, tg_id)
        )
        await self.add_event(tg_id, "device", "Устройство отключено")
        return True

    # ── события и обращения ────────────────────────────────
    async def add_event(self, tg_id: int, kind: str, text: str) -> None:
        await self._execute(
            "INSERT INTO events (tg_id, kind, text, created_at) VALUES (?, ?, ?, ?)",
            (tg_id, kind, text, to_iso(utcnow())),
        )

    async def list_events(self, tg_id: int, limit: int = 8) -> list[aiosqlite.Row]:
        return await self._fetchall(
            "SELECT * FROM events WHERE tg_id = ? ORDER BY id DESC LIMIT ?",
            (tg_id, limit),
        )

    async def add_ticket(self, tg_id: int, category: str, text: str) -> dict:
        ticket_id = await self._execute(
            "INSERT INTO tickets (tg_id, number, category, text, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (tg_id, "…", category, text, to_iso(utcnow())),
        )
        number = f"RV-{ticket_id:05d}"
        await self._execute("UPDATE tickets SET number = ? WHERE id = ?", (number, ticket_id))
        return {"id": ticket_id, "number": number, "category": category, "text": text, "status": "open"}

    async def list_tickets(self, tg_id: int) -> list[aiosqlite.Row]:
        return await self._fetchall(
            "SELECT * FROM tickets WHERE tg_id = ? ORDER BY id DESC", (tg_id,)
        )

    async def add_partner(
        self, tg_id: int, platform: str, audience: int, link: str, comment: str | None
    ) -> dict:
        partner_id = await self._execute(
            "INSERT INTO partners (tg_id, platform, audience, link, comment, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (tg_id, platform, audience, link, comment, to_iso(utcnow())),
        )
        return {"id": partner_id, "status": "pending"}

    async def partner_for(self, tg_id: int):
        return await self._fetchone(
            "SELECT * FROM partners WHERE tg_id = ? ORDER BY id DESC LIMIT 1", (tg_id,)
        )

    # ── статистика ──────────────────────────────────────────
    async def stats(self) -> dict[str, int]:
        now = to_iso(utcnow())
        users = await self._fetchone("SELECT COUNT(*) AS c FROM users")
        subs = await self._fetchone(
            "SELECT COUNT(*) AS c FROM subscriptions WHERE expires_at > ?", (now,)
        )
        paid_stars = await self._fetchone(
            "SELECT COALESCE(SUM(amount), 0) AS s FROM payments "
            "WHERE status = 'paid' AND currency = 'XTR'"
        )
        paid_rub = await self._fetchone(
            "SELECT COALESCE(SUM(amount), 0) AS s FROM payments "
            "WHERE status = 'paid' AND currency = 'RUB'"
        )
        pending = await self._fetchone(
            "SELECT COUNT(*) AS c FROM payments WHERE status = 'pending'"
        )
        return {
            "users": int(users["c"]) if users else 0,
            "active_subs": int(subs["c"]) if subs else 0,
            "stars": int(paid_stars["s"]) if paid_stars else 0,
            "rub": int(paid_rub["s"]) if paid_rub else 0,
            "pending": int(pending["c"]) if pending else 0,
        }


db = Database()
