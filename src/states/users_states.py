from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

class Register(StatesGroup):
    full_name = State()
    birth_date = State()
    phone = State()
    waiting_for_promo = State()
