"""FSM-состояния (нужны для рассылки в админке)."""

from aiogram.fsm.state import State, StatesGroup


class AdminBroadcast(StatesGroup):
    waiting_text = State()
    confirm = State()
