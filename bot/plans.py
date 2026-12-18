"""Тарифы и расчёт цены. Цена считается ТОЛЬКО здесь, на сервере.

Frontend только показывает то, что вернул сервер: подменить сумму нельзя.
"""

from __future__ import annotations

from dataclasses import dataclass

MONTHS: tuple[int, ...] = (1, 3, 6, 12)

# базовая цена за период; в неё уже входят 2 устройства, ₽
BASE_PRICE: dict[int, int] = {1: 100, 3: 250, 6: 450, 12: 790}

# в базовую подписку уже входят 2 устройства
INCLUDED_DEVICES = 2

# каждое дополнительное устройство: ₽ за месяц
DEVICE_MONTH_RUB = 60
MAX_DEVICES = 10

# сколько звёзд в рубле (для оплаты Telegram Stars)
STARS_PER_RUB = 0.6

PLAN_BY_MONTHS: dict[int, str] = {1: "start", 3: "standard", 6: "premium", 12: "ultimate"}


@dataclass(frozen=True)
class Plan:
    code: str
    title: str
    days: int
    devices: int
    price_rub: int
    stars: int
    emoji: str
    note: str = ""


def _make(code: str, title: str, months: int, emoji: str, note: str) -> Plan:
    price = BASE_PRICE[months]
    return Plan(
        code=code,
        title=title,
        days=months * 30,
        devices=INCLUDED_DEVICES,
        price_rub=price,
        stars=round(price * STARS_PER_RUB),
        emoji=emoji,
        note=note,
    )


PLANS: dict[str, Plan] = {
    "start": _make("start", "1 месяц", 1, "⚡️", "Первый шаг"),
    "standard": _make("standard", "3 месяца", 3, "🔥", "Выгодно"),
    "premium": _make("premium", "6 месяцев", 6, "💎", "Хит продаж"),
    "ultimate": _make("ultimate", "12 месяцев", 12, "👑", "Лучшая цена"),
}

PLAN_ORDER: tuple[str, ...] = ("start", "standard", "premium", "ultimate")

TRIAL_CODE = "trial"
TRIAL_DAYS = 3
TRIAL_DEVICES = INCLUDED_DEVICES


def normalize_months(value: int) -> int:
    """Ближайший допустимый срок из MONTHS."""
    return min(MONTHS, key=lambda m: abs(m - int(value or 1)))


def normalize_devices(value: int) -> int:
    return max(INCLUDED_DEVICES, min(MAX_DEVICES, int(value or INCLUDED_DEVICES)))


def quote(months: int, devices: int) -> dict:
    """Единый расчёт: 2 устройства включены, доп. слоты — за весь срок."""
    months = normalize_months(months)
    devices = normalize_devices(devices)

    extra_devices = max(0, devices - INCLUDED_DEVICES)
    base = BASE_PRICE[months]
    extra = extra_devices * DEVICE_MONTH_RUB * months
    total = base + extra

    full = (BASE_PRICE[1] + extra_devices * DEVICE_MONTH_RUB) * months
    saving = max(0, full - total)

    return {
        "months": months,
        "devices": devices,
        "included_devices": INCLUDED_DEVICES,
        "extra_devices": extra_devices,
        "extra_price": extra,
        "total": total,
        "per_month": round(total / months),
        "saving": saving,
        "stars": round(total * STARS_PER_RUB),
        "plan_code": PLAN_BY_MONTHS[months],
        "base_price": base,
        "device_month_rub": DEVICE_MONTH_RUB,
        "max_devices": MAX_DEVICES,
        "base_prices": {str(m): p for m, p in BASE_PRICE.items()},
    }


def plan_for_months(months: int) -> Plan:
    return PLANS[PLAN_BY_MONTHS[normalize_months(months)]]


def months_for_code(code: str) -> int:
    for months, plan_code in PLAN_BY_MONTHS.items():
        if plan_code == code:
            return months
    return 1


def get_plan(code: str) -> Plan | None:
    return PLANS.get(code)
