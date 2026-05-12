import random
import string
from datetime import datetime

import qrcode
from io import BytesIO

from aiogram import Router, F
from aiogram.filters import CommandStart, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    Message,
    ReplyKeyboardMarkup,
    KeyboardButton,
    BufferedInputFile,
    CallbackQuery,
    ReplyKeyboardRemove
)

from src.database.branch_db import BranchDatabase
from src.database.users_db import Database
from src.keyboards.default.MainMenu import get_main_menu
from src.keyboards.default.sellerMenu import sellerMenu
from src.keyboards.default.adminMenu import adminMenu
from src.states.users_states import Register
from src.states.seller_states import GiveCashback

router = Router()

# Bot username (Deep link uchun)
BOT_USERNAME = "Cashback_test26_bot"


# --- YORDAMCHI FUNKSIYALAR ---

def generate_account_number():
    """16 xonali tasodifiy raqam"""
    return ''.join(random.choices(string.digits, k=16))


def generate_qr_locally(data: str):
    """QR kod generatsiyasi"""
    qr = qrcode.QRCode(version=1, box_size=10, border=4)
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    output = BytesIO()
    img.save(output, format="PNG")
    return output.getvalue()


def clean_to_9_digits(phone: str) -> str:
    """Raqamni har qanday belgidan tozalab, faqat oxirgi 9 tasini qaytaradi"""
    digits = "".join(filter(str.isdigit, phone))
    return digits[-9:] if len(digits) >= 9 else digits

# --- ASOSIY START HANDLER ---

@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, state: FSMContext, db: Database,
                    branch_db: BranchDatabase):
    args = command.args if command else None
    telegram_id = message.from_user.id

    # 1. ADMIN TEKSHIRUVI
    if await db.is_admin(telegram_id):
        await message.answer(f"Salom Admin, {message.from_user.first_name}! 🛠", reply_markup=adminMenu)
        return

    # 2. DEEP LINK (Sotuvchi mijozni skanerlaganda)
    if args:
        if await db.is_user_seller(telegram_id):
            target_user = await db.get_user_by_account(args)
            if target_user:
                await state.update_data(target_id=target_user.telegram_id, target_name=target_user.first_name)
                await message.answer(
                    f"✅ <b>Mijoz topildi!</b>\n👤 Ism: {target_user.first_name}\n💰 Balans: {target_user.balance:,} so'm\n\n"
                    f"💵 Xarid summasini kiriting:", parse_mode="HTML"
                )
                await state.set_state(GiveCashback.waiting_for_amount)
                return
            await message.answer("❌ Xato: Foydalanuvchi topilmadi.")
            return

    # 3. MAVJUD FOYDALANUVCHINI TEKSHIRISH
    user = await db.get_user(telegram_id)
    if user:
        if user.is_seller:
            await message.answer(f"Xush kelibsiz, {user.first_name}! 👨‍💼", reply_markup=sellerMenu)
        else:
            kb = await get_main_menu(branch_db)
            await message.answer(f"Xush kelibsiz, {user.first_name}! 😊", reply_markup=kb)
        return

    # 4. YANGI FOYDALANUVCHI: Birinchi qadam - Telefon raqam
    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📱 Telefon raqamni yuborish", request_contact=True)]],
        resize_keyboard=True, one_time_keyboard=True
    )
    await message.answer(
        "Assalomu alaykum! Keshbek botiga xush kelibsiz.\n\n"
        "Xizmatdan foydalanish uchun telefon raqamingizni yuboring:",
        reply_markup=kb
    )
    await state.set_state(Register.phone)


# --- TELEFONNI QABUL QILISH VA BAZA BILAN SOLISHTIRISH ---

def clean_to_9_digits(phone: str) -> str:
    """Raqamni har qanday belgidan tozalab, faqat oxirgi 9 tasini qaytaradi"""
    digits = "".join(filter(str.isdigit, phone))
    return digits[-9:] if len(digits) >= 9 else digits


@router.message(Register.phone, F.or_(F.contact, F.text))
async def process_phone(message: Message, state: FSMContext, db: Database, branch_db: BranchDatabase):
    raw_phone = message.contact.phone_number if message.contact else message.text
    phone = clean_to_9_digits(raw_phone)

    if len(phone) != 9:
        await message.answer("Telefon raqamni kiriting")
        await message.answer("⚠️ 9 ta raqam kiriting (Namuna: 991112233)")
        return

    telegram_id = message.from_user.id
    existing_user = await db.link_telegram_to_gbs_user(phone, telegram_id)

    if existing_user:
        # GBSda bor mijoz. Endi tug'ilgan kunini tekshiramiz
        if existing_user.birth_date:
            # Tug'ilgan kuni ham bor ekan -> Darhol menyuga
            kb = await get_main_menu(branch_db)
            await message.answer(
                f"✅ Xush kelibsiz, {existing_user.first_name}!\n"
                f"💰 Balans: {existing_user.balance:,} so'm",
                reply_markup=kb
            )
            await state.clear()
        else:
            # Mijoz bor, lekin tug'ilgan kuni yo'q -> So'raymiz
            await state.update_data(phone=phone, is_existing=True)
            await message.answer(
                f"Xush kelibsiz, {existing_user.first_name}!\n"
                f"Iltimos, tug'ilgan kuningizni kiriting (bonuslar uchun):\n"
                f"<i>Namuna: 25.05.1995</i>",
                parse_mode="HTML", reply_markup=ReplyKeyboardRemove()
            )
            await state.set_state(Register.birth_date)
    else:
        # Mutlaqo yangi mijoz
        await state.update_data(phone=phone, is_existing=False)
        await message.answer("Ism va familiyangizni kiriting:", reply_markup=ReplyKeyboardRemove())
        await state.set_state(Register.full_name)

# --- ISMNI QABUL QILISH ---

@router.message(Register.full_name)
async def process_name(message: Message, state: FSMContext):
    await state.update_data(full_name=message.text)

    # Ismdan keyin doim tug'ilgan kun so'raladi (chunki bu yangi mijoz)
    await message.answer(
        "Tug'ilgan kuningizni kiriting:\n"
        "<i>Format: kun.oy.yil (masalan: 25.05.1995)</i>",
        parse_mode="HTML"
    )
    await state.set_state(Register.birth_date)


# --- TUG'ILGAN KUN VA YAKUNIY RO'YXATDAN O'TISH ---

@router.message(Register.birth_date)
async def process_birth_date(message: Message, state: FSMContext, db: Database, branch_db: BranchDatabase):
    date_text = message.text.strip()
    try:
        birth_date = datetime.strptime(date_text, "%d.%m.%Y").date()
        data = await state.get_data()
        telegram_id = message.from_user.id

        if data.get('is_existing'):
            # 1-holat: GBS mijozining faqat tug'ilgan kunini yangilaymiz
            await db.update_user_birth_date(telegram_id, birth_date)
            await message.answer("Ma'lumotlaringiz yangilandi! ✅")
        else:
            # 2-holat: Yangi mijozni yaratamiz (Ism, Telefon, Hisob raqam va h.k.)
            account_num = generate_account_number()
            name_parts = data['full_name'].split()
            f_name = name_parts[0]
            l_name = name_parts[1] if len(name_parts) > 1 else ""

            await db.add_user(
                telegram_id=telegram_id,
                first_name=f_name,
                last_name=l_name,
                phone_number=data['phone'],
                account_number=account_num,
                birth_date=birth_date
            )

        # Har ikkala holatda ham menyuga yuboramiz
        kb = await get_main_menu(branch_db)
        await message.answer("Xush kelibsiz!", reply_markup=kb)
        await state.clear()

    except ValueError:
        await message.answer("⚠️ Sana xato. Namuna: 25.05.1995")


# --- OBUNANI TEKSHIRISH (CALLBACK) ---

@router.callback_query(F.data == "check_subs")
async def check_subs_callback(call: CallbackQuery, state: FSMContext, db: Database, branch_db: BranchDatabase):
    # Bu yerda obuna mantiig'ini tekshirish (Middleware-ga qo'yganingiz ma'qul)
    await call.message.delete()
    await cmd_start(call.message, None, state, db, branch_db)