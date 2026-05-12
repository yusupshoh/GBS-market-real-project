from aiogram.fsm.state import StatesGroup, State


class GroupStates(StatesGroup):
    waiting_for_group_info = State()