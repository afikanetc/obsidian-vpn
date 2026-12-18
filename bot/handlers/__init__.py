from __future__ import annotations

from bot.handlers import admin, buy, keys, referral, start, support, trial
from bot.handlers.start import router as start_router

routers = [
    start.router,
    buy.router,
    trial.router,
    keys.router,
    referral.router,
    support.router,
    admin.router,
]
