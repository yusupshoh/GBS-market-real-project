from aiogram import Router, F, Bot
from aiogram.types import Message, BufferedInputFile
from aiogram.fsm.context import FSMContext
from src.database.users_db import Database
from src.database.cashback_db import CashbackDB
from src.handlers.users.start import generate_qr_locally
from src.states.seller_states import GiveCashback
import logging
from config.config import Config

router = Router()
logger = logging.getLogger(__name__)
BOT_USERNAME = "Cashback_test26_bot"


@router.message(F.text == "💳 Balans")
async def show_balance_with_qr(message: Message, db: Database, config: Config):
    # 1. Avval foydalanuvchini o'zimizning bazadan (Postgres) olamiz
    user = await db.get_user(message.from_user.id)
    if not user:
        return await message.answer("❌ Ro'yxatdan o'tilmagan.")

    # 2. GBS (Firebird) dan eng so'nggi balansni olish
    # Buning uchun Database klassingizda get_gbs_balance degan metod bo'lishi kerak
    current_balance = user.balance

    try:
        # Firebird konfiguratsiyasi
        fb_config = {
            'dsn': config.fb.dsn,
            'user': config.fb.user,
            'password': config.fb.password,
            'charset': 'UTF8'
        }

        # GBS dan balansni tekshiramiz (gbs_uid orqali)
        if user.gbs_uid:
            gbs_data = await db.get_gbs_user_data(fb_config, user.gbs_uid)
            if gbs_data:
                current_balance = gbs_data['balance']
                # Postgresdagi balansni ham yangilab qo'yamiz (sinxronlik uchun)
                await db.update_user_balance(user.telegram_id, current_balance)
    except Exception as e:
        logger.error(f"GBS dan balans olishda xatolik: {e}")
        # Xatolik bo'lsa Postgresdagi eski balans ko'rsatilaveradi

    # 3. QR kod va Caption tayyorlash
    deep_link = f"https://t.me/{BOT_USERNAME}?start={user.account_number}"
    qr_bytes = generate_qr_locally(deep_link)
    photo_file = BufferedInputFile(qr_bytes, filename=f"qr_{user.account_number}.png")

    # Balansni chiroyli formatlash (100 000 so'm)
    formatted_balance = f"{int(current_balance):,}".replace(",", " ")

    caption = (
        f"👤 <b>Foydalanuvchi:</b> {user.first_name}\n"
        f"💳 <b>Hisob:</b> <code>{user.account_number}</code>\n"
        f"💰 <b>Balans:</b> <b>{formatted_balance} so'm</b>\n\n"
        f"ℹ️ <i>Keshbek olish yoki to'lov qilish uchun ushbu QR-kodni sotuvchiga ko'rsating.</i>"
    )

    await message.answer_photo(photo=photo_file, caption=caption, parse_mode="HTML")

@router.message(F.text.in_({"💳 Keshbek berish", "💳 Cashback"}))
async def start_cashback(message: Message, state: FSMContext, db: Database):
    user_id = message.from_user.id

    # Ikkala huquqni ham tekshiramiz
    is_seller = await db.is_user_seller(user_id)
    is_admin = await db.is_admin(user_id)  # is_admin funksiyasi db'da bor deb hisoblaymiz

    # Agar na sotuvchi va na admin bo'lsa
    if not (is_seller or is_admin):
        return await message.answer("❌ Kechirasiz, bu funksiya faqat sotuvchilar va adminlar uchun!")

    await message.answer(
        "Keshbek berish uchun mijozning <b>telefon raqamini</b> yoki <b>16 xonali hisob raqamini</b> yozing:",
        parse_mode="HTML"
    )
    await state.set_state(GiveCashback.waiting_for_account)


@router.message(GiveCashback.waiting_for_account)
async def process_account_search(message: Message, state: FSMContext, db: Database):
    query = message.text.strip() if message.text else ""
    target_user = await db.get_user_by_phone_or_account(query)
    if not target_user:
        return await message.answer(f"🔍 Qidiruv: <code>{query}</code>\n❌ Foydalanuvchi topilmadi.", parse_mode="HTML")

    await state.update_data(target_id=target_user.telegram_id, target_name=target_user.first_name)
    await message.answer(
        f"✅ <b>Foydalanuvchi topildi!</b>\n\n"
        f"👤 <b>Ism:</b> {target_user.first_name} {target_user.last_name or ''}\n"
        f"💰 <b>Joriy balans:</b> {target_user.balance:,} so'm\n\n"
        f"💵 <b>Xarid summasini kiriting:</b>", parse_mode="HTML"
    )
    await state.set_state(GiveCashback.waiting_for_amount)


@router.message(GiveCashback.waiting_for_amount, F.text)
async def process_amount(message: Message, state: FSMContext, db: Database, cashback_db: CashbackDB, bot: Bot):
    if not message.text.isdigit():
        return await message.answer("⚠️ Iltimos, faqat raqam kiriting!")

    amount = int(message.text)

    # DINAMIK FOIZNI ANIQLASH (Eng muhim joyi!)
    percent = await cashback_db.get_percent_for_amount(amount)
    cashback_val = int(amount * percent)

    data = await state.get_data()
    target_id = data.get("target_id")
    target_name = data.get("target_name")

    success = await db.update_user_balance(target_id, cashback_val)

    if success:
        await message.answer(
            f"✅ <b>Muvaffaqiyatli!</b>\n\n"
            f"👤 Mijoz: {target_name}\n"
            f"🛒 Xarid: {amount:,} so'm\n"
            f"📊 Qo'llanilgan foiz: <b>{int(percent * 100)}%</b>\n"
            f"🎁 Keshbek: <b>{cashback_val:,} so'm</b>",
            parse_mode="HTML"
        )
        try:
            await bot.send_message(
                target_id,
                f"🎁 Sizga keshbek kelib tushdi!\n\n"
                f"🛒 Xarid: {amount:,} so'm ({int(percent * 100)}%)\n"
                f"💰 Keshbek: <b>{cashback_val:,} so'm</b>\n"
                f"Sizni yana kutib qolamiz! 😊",
                parse_mode="HTML"
            )
        except:
            pass
    else:
        await message.answer("❌ Xatolik! Bazaga yozishda muammo.")
    await state.clear()