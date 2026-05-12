from aiogram.fsm.state import StatesGroup, State

class ChannelStates(StatesGroup):
    waiting_for_channel_info = State()