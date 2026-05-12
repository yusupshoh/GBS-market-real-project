from aiogram.fsm.state import StatesGroup, State

class GiveCashback(StatesGroup):
    waiting_for_account = State()
    waiting_for_amount = State()