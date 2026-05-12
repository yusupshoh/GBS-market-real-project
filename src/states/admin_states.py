from aiogram.fsm.state import StatesGroup, State

class AdminMgmtStates(StatesGroup):
    waiting_for_add_admin_id = State()
    waiting_for_remove_admin_id = State()
    waiting_for_add_seller_id = State()
    waiting_for_remove_seller_id = State()
    waiting_for_ad_content = State()

class BranchStates(StatesGroup):
    waiting_for_name = State()
    waiting_for_address = State()
    waiting_for_location = State()

class CashbackSetupStates(StatesGroup):
    waiting_for_tiers = State()

class DiscountStates(StatesGroup):
    waiting_for_account = State()
    waiting_for_amount = State()
    waiting_for_promo_code = State()  # Kod nomi (masalan: RAMAZON2024)
    waiting_for_promo = State()
    waiting_for_promo_limit_type = State
    waiting_for_promo_days = State()
    waiting_for_promo_reward = State()  # Qancha pul beradi
    waiting_for_promo_limit = State()  # Necha kishi ishlata oladi
    waiting_for_promo_date = State()  # Qachongacha amal qiladi