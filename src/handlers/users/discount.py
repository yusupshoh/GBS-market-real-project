from aiogram import Router, F, Bot
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, InlineKeyboardButton, InlineKeyboardMarkup, CallbackQuery
from src.database.users_db import Database
from src.database.cashback_db import CashbackDB
from src.states.admin_states import DiscountStates
from src.states.users_states import Register

router = Router()

@router.message(F.text == "🎁 Chegirma")
async def discount_menu(message: Message, db: Database):
    if not await db.is_admin(message.from_user.id):
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 Hisob raqam orqali", callback_data="give_by_account")],
        [InlineKeyboardButton(text="🆕 Yangi Promokod yaratish", callback_data="create_promo")]
    ])
    await message.answer("Qanday turdagi chegirma bermoqchisiz?", reply_markup=kb)

@router.callback_query(F.data == "create_promo")
async def cmd_create_promo(call: CallbackQuery, state: FSMContext):
    await call.message.answer("Yangi promokod uchun nom kiriting (masalan: UZBEKISTAN):")
    await state.set_state(DiscountStates.waiting_for_promo_code)

@router.message(DiscountStates.waiting_for_promo_code)
async def process_promo_name(message: Message, state: FSMContext):
    await state.update_data(promo_code=message.text.upper().strip())
    await message.answer("Ushbu promokod foydalanuvchiga qancha bonus beradi? (Masalan: 5000)")
    await state.set_state(DiscountStates.waiting_for_promo_reward)

@router.message(DiscountStates.waiting_for_promo_reward)
async def process_promo_reward(message: Message, state: FSMContext):
    if not message.text.isdigit():
        return await message.answer("Faqat raqam kiriting!")
    await state.update_data(reward=int(message.text))
    await message.answer("Necha kishi ishlata oladi? (Masalan: 100)")
    await state.set_state(DiscountStates.waiting_for_promo_limit)


@router.message(DiscountStates.waiting_for_promo_limit)
async def process_promo_limit(message: Message, state: FSMContext, cashback_db: CashbackDB):  # cashback_db ni oling
    if not message.text.isdigit():
        return await message.answer("Limitni raqamda kiriting!")

    limit = int(message.text)
    data = await state.get_data()

    # MANA BU YERDA BAZAGA YOZISH KERAK:
    success = await cashback_db.create_promocode(
        code=data['promo_code'],
        reward=data['reward'],
        limit=int(message.text)
    )

    if success:
        await message.answer(
            f"✅ Promokod bazaga saqlandi!\n\n"
            f"🎫 Kod: {data['promo_code']}\n"
            f"💰 Bonus: {data['reward']:,} so'm\n"
            f"👥 Limit: {limit} ta"
        )
    else:
        await message.answer("❌ Bazaga yozishda xatolik yuz berdi.")

    await state.clear()


@router.message(F.text.startswith("/"))
async def use_promo_handler(message: Message, cashback_db: CashbackDB):
    # Promokod matnini tozalash
    raw_code = message.text.upper().replace("/", "").strip()

    if not raw_code:
        return

    # Bazadagi barcha tekshiruv va amallarni bitta metodda bajaramiz
    success, result_message = await cashback_db.use_promocode_safe(
        user_id=message.from_user.id,
        code=raw_code
    )

    # Natijani foydalanuvchiga yuboramiz
    await message.answer(result_message)


@router.callback_query(F.data == "give_by_account")
async def process_give_by_account(call: CallbackQuery, state: FSMContext):
    # Callbackni yopish (soat belgisi ketishi uchun)
    await call.answer()

    # Adminga ko'rsatma berish
    await call.message.answer(
        "🔍 Mijozning <b>16 xonali hisob raqamini</b> yoki telefonini kiriting:",
        parse_mode="HTML"
    )

    # State-ni o'rnatish (Sizning eski find_user_for_discount handleringiz buni ushlaydi)
    await state.set_state(DiscountStates.waiting_for_account)


@router.message(DiscountStates.waiting_for_account)
async def find_user_for_discount(message: Message, state: FSMContext, db: Database):
    # 1. Kiruvchi matnni tozalash
    query = message.text.strip()

    # 2. Bazadan qidirish (Telefon yoki 16 xonali raqam orqali)
    target_user = await db.get_user_by_phone_or_account(query)

    # 3. Agar foydalanuvchi topilmasa
    if not target_user:
        return await message.answer(
            "❌ <b>Foydalanuvchi topilmadi.</b>\n\n"
            "Iltimos, ma'lumotlarni qayta tekshirib kiriting:\n"
            "• Telefon (masalan: +998901234567)\n"
            "• Hisob raqam (16 xonali)",
            parse_mode="HTML"
        )

    # 4. Topilgan foydalanuvchi ma'lumotlarini state-ga saqlash
    # Keyingi qadamda (amount kiritilganda) kerak bo'ladi
    await state.update_data(
        target_id=target_user.telegram_id,
        target_name=target_user.first_name,
        target_acc=target_user.account_number
    )

    # 5. Foydalanuvchi haqida admin uchun vizual ma'lumot
    user_info = (
        f"👤 <b>Mijoz topildi:</b>\n"
        f"━━━━━━━━━━━━━━━\n"
        f"<b>👤 Ism:</b> {target_user.first_name} {target_user.last_name or ''}\n"
        f"<b>📞 Tel:</b> <code>{target_user.phone_number}</code>\n"
        f"<b>💳 Hisob:</b> <code>{target_user.account_number}</code>\n"
        f"<b>💰 Joriy balans:</b> {target_user.balance:,} so'm\n"
        f"━━━━━━━━━━━━━━━\n\n"
        f"💵 <b>Qancha bonus (keshbek) bermoqchisiz?</b>\n"
        f"<i>Faqat raqam kiriting (masalan: 10000)</i>"
    )

    # 6. Bekor qilish tugmasini ham qo'shish tavsiya etiladi
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel_action")]
    ])

    await message.answer(user_info, reply_markup=kb, parse_mode="HTML")

    # 7. Keyingi holatga o'tkazish
    await state.set_state(DiscountStates.waiting_for_amount)


@router.message(F.text == "🎫 Promokod")
async def start_promo_usage(message: Message, state: FSMContext):
    await message.answer(
        "🎁 <b>Aksiya promokodini kiriting:</b>\n\n"
        "<i>Namuna: RAMAZON2024</i>",
        parse_mode="HTML"
    )
    await state.set_state(Register.waiting_for_promo)  # Yangi state nomi


# 2. Kodni qabul qilish va tekshirish
@router.message(Register.waiting_for_promo)
async def process_promo_code(message: Message, state: FSMContext, cashback_db: CashbackDB):
    code = message.text.upper().strip()
    user_id = message.from_user.id

    # 1. Promokodni tekshirish (faqat mavjudligini bilish uchun)
    promo = await cashback_db.get_promocode(code)

    if not promo:
        return await message.answer(
            "❌ <b>Xato yoki muddati o'tgan promokod!</b>",
            parse_mode="HTML"
        )


    success, result_message = await cashback_db.use_promocode(user_id, code)

    if success:
        # success True bo'lsa, balans oshdi va tarixga yozildi
        await message.answer(
            f"🎉 <b>Tabriklaymiz!</b>\n\n"
            f"Hisobingizga <b>{promo.reward_amount:,} so'm</b> bonus qo'shildi! 💰",
            parse_mode="HTML"
        )
    else:
        # Xatolik xabarini (masalan: "Oldin ishlatgansiz") bazadan qaytgan matn orqali chiqaramiz
        await message.answer(f"❌ {result_message}")

    await state.clear()

@router.callback_query(F.data.startswith("give_gift_"))
async def birthday_gift_callback(call: CallbackQuery, state: FSMContext, db: CashbackDB):
    account_num = call.data.split("_")[2]
    target_user = await db.get_user_by_account(account_num)

    if not target_user:
        return await call.answer("❌ Foydalanuvchi topilmadi")

    # --- TEKSHIRUV ---
    already_given = await db.is_birthday_bonus_given(target_user.telegram_id)
    if already_given:
        return await call.message.edit_text(
            f"⚠️ <b>Kechirasiz!</b>\n\n{target_user.first_name}ga bugun allaqachon boshqa admin tomonidan sovg'a berilgan.",
            parse_mode="HTML"
        )
    # -----------------

    await state.update_data(
        target_id=target_user.telegram_id,
        target_name=target_user.first_name,
        is_birthday_gift=True  # Bu tug'ilgan kun sovg'asi ekanini belgilaymiz
    )

    await call.message.answer(f"🎁 <b>{target_user.first_name}</b> uchun summa kiriting:")
    await state.set_state(DiscountStates.waiting_for_amount)
    await call.answer()


@router.message(DiscountStates.waiting_for_amount)
async def process_discount_amount(message: Message, state: FSMContext, db: Database, bot: Bot):
    if not message.text.isdigit():
        return await message.answer("⚠️ Iltimos, raqam kiriting!")

    amount = int(message.text)
    data = await state.get_data()
    target_id = data.get("target_id")
    is_birthday = data.get("is_birthday_gift", False)

    # 1. Balansni oshirish
    success = await db.update_user_balance(target_id, amount)

    if success:
        # 2. Agar tug'ilgan kun sovg'asi bo'lsa, logga yozish
        if is_birthday:
            await db.add_birthday_log(
                user_id=target_id,
                admin_id=message.from_user.id,
                amount=amount
            )

        # 3. Adminga tasdiqlash xabari
        await message.answer(f"✅ Bonus muvaffaqiyatli o'tkazildi: <b>{amount:,} so'm</b>", parse_mode="HTML")

        # 4. Mijozga xushxabar yuborish
        try:
            msg_text = (
                f"🥳 <b>Tug'ilgan kuningiz muborak bo'lsin!</b>\n\n"
                f"Sizga maxsus sovg'a tariqasida <b>{amount:,} so'm</b> bonus taqdim etildi! 🎁"
            ) if is_birthday else (
                f"💰 Hisobingizga <b>{amount:,} so'm</b> keshbek qo'shildi!"
            )

            await bot.send_message(chat_id=target_id, text=msg_text, parse_mode="HTML")
        except Exception as e:
            await message.answer(f"⚠️ Mijozga xabar yuborib bo'lmadi (botni bloklagan bo'lishi mumkin).")

    else:
        await message.answer("❌ Xatolik! Balansni yangilab bo'lmadi.")

    await state.clear()