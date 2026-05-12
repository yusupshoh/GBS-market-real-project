from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram import html
from src.keyboards.inline.inline_menu import SUBJECTS
from src.database.feedback_db import FeedbackDB
from src.database.users_db import Database
from src.states.feedback_states import FeedbackState

router = Router()


@router.message(F.text == "💬 Taklif va shikoyatlar")
async def start_feedback(message: Message, state: FSMContext):
    """Foydalanuvchiga mavzular ro'yxatini Inline tugma qilib ko'rsatish"""

    buttons = []
    # Tugmalarni har qatorda 2 tadan qilib chiroyli joylashtiramiz
    for i in range(0, len(SUBJECTS), 2):
        row = [InlineKeyboardButton(text=SUBJECTS[i], callback_data=f"subj_{SUBJECTS[i]}")]
        if i + 1 < len(SUBJECTS):
            row.append(InlineKeyboardButton(text=SUBJECTS[i + 1], callback_data=f"subj_{SUBJECTS[i + 1]}"))
        buttons.append(row)

    # Bekor qilish tugmasini pastga qo'shamiz
    buttons.append([InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel_feedback")])

    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

    await message.answer(
        "Marhamat, murojaatingiz mavzusini tanlang:",
        reply_markup=keyboard
    )
    await state.set_state(FeedbackState.waiting_for_subject)


@router.callback_query(FeedbackState.waiting_for_subject, F.data.startswith("subj_"))
async def select_subject(call: CallbackQuery, state: FSMContext):
    """Mavzuni xotiraga (FSM) saqlash va foydalanuvchidan matn so'rash"""
    # Callback data dan mavzuni ajratib olamiz
    subject = call.data.replace("subj_", "")
    await state.update_data(chosen_subject=subject)

    await call.message.edit_text(
        f"Siz **'{subject}'** mavzusini tanladingiz. ✅\n\n"
        "Endi murojaatingiz matnini batafsil yozib yuboring:",
        parse_mode="Markdown"
    )
    await state.set_state(FeedbackState.waiting_for_text)


@router.message(FeedbackState.waiting_for_text)
async def process_feedback_final(message: Message, state: FSMContext, feedback_db: FeedbackDB):
    """Matnni qabul qilish va FeedbackDB orqali bazaga saqlash"""
    data = await state.get_data()
    subject = data.get("chosen_subject")
    feedback_text = message.text

    # Matn uzunligini tekshirish
    if not feedback_text or len(feedback_text) < 5:
        await message.answer("⚠️ Iltimos, fikringizni biroz batafsilroq yozing (kamida 5 ta belgi).")
        return

    # FeedbackDB klassidagi funksiya orqali bazaga yozish
    success = await feedback_db.add_feedback(
        user_id=message.from_user.id,
        subject=subject,
        message_text=feedback_text
    )

    if success:
        await message.answer(
            f"✅ Rahmat! Murojaatingiz qabul qilindi.\n\n"
            f"📌 **Mavzu:** {subject}\n"
            f"📩 **Xabar:** {feedback_text}",
            parse_mode="Markdown"
        )
    else:
        await message.answer("❌ Kechirasiz, xabarni saqlashda texnik nosozlik yuz berdi.")

    # Holatni (State) tozalash
    await state.clear()


@router.callback_query(F.data == "cancel_feedback")
async def cancel_feedback(call: CallbackQuery, state: FSMContext):
    """Jarayonni bekor qilish tugmasi bosilganda"""
    current_state = await state.get_state()
    if current_state is None:
        return

    await state.clear()
    await call.message.edit_text("🚫 Murojaat yuborish bekor qilindi.")


@router.message(F.text == "📥 Murojaatlar")
async def show_all_feedbacks(message: Message, db: Database, feedback_db: FeedbackDB, state: FSMContext):
    is_seller = await db.is_user_seller(message.from_user.id)
    if not is_seller: return

    feedbacks = await feedback_db.get_all_feedbacks_with_users()
    if not feedbacks:
        await message.answer("Hozircha murojaatlar mavjud emas. 📭")
        return

    await send_feedback_page(message, feedbacks, page=0)


async def send_feedback_page(message: Message, feedbacks, page: int):
    items_per_page = 20  # 4 qator * 5 tugma
    start_idx = page * items_per_page
    end_idx = start_idx + items_per_page
    current_items = feedbacks[start_idx:end_idx]

    text = f"📂 **Murojaatlar ro'yxati** (Sahifa: {page + 1})\n\n"
    buttons = []
    current_row = []

    for i, item in enumerate(current_items, start=start_idx + 1):
        fb, f_name, l_name = item
        full_name = f"{f_name} {l_name or ''}"
        text += f"{i}. {full_name} — {fb.subject}\n"

        # Raqamli tugma
        current_row.append(InlineKeyboardButton(text=str(i), callback_data=f"view_fb_{fb.id}_{page}"))

        if len(current_row) == 5:
            buttons.append(current_row)
            current_row = []

    if current_row: buttons.append(current_row)

    # Navigatsiya tugmalari (5-qator)
    nav_row = []
    if page > 0:
        nav_row.append(InlineKeyboardButton(text="⬅️ Orqaga", callback_data=f"feed_page_{page - 1}"))
    if end_idx < len(feedbacks):
        nav_row.append(InlineKeyboardButton(text="Oldinga ➡️", callback_data=f"feed_page_{page + 1}"))

    if nav_row: buttons.append(nav_row)

    kb = InlineKeyboardMarkup(inline_keyboard=buttons)

    if isinstance(message, Message):
        await message.answer(text, reply_markup=kb, parse_mode="Markdown")
    else:  # CallbackQuery orqali kelsa (edit_text)
        await message.edit_text(text, reply_markup=kb, parse_mode="Markdown")


@router.callback_query(F.data.startswith("feed_page_"))
async def process_page_callback(call: CallbackQuery, feedback_db: FeedbackDB):
    page = int(call.data.split("_")[2])
    feedbacks = await feedback_db.get_all_feedbacks_with_users()
    await send_feedback_page(call.message, feedbacks, page)


@router.callback_query(F.data.startswith("view_fb_"))
async def view_single_feedback(call: CallbackQuery, db: Database, feedback_db: FeedbackDB):
    parts = call.data.split("_")
    fb_id = int(parts[2])
    current_page = int(parts[3])

    fb = await feedback_db.get_feedback_by_id(fb_id)
    if not fb:
        await call.answer("Murojaat topilmadi! ❌", show_alert=True)
        return

    user = await db.get_user(fb.user_id)

    # Ism-familiyani xavfsiz matn ko'rinishida tayyorlaymiz
    if user:
        f_name = html.quote(user.first_name or "Foydalanuvchi")
        l_name = html.quote(user.last_name or "")
        full_name = f"{f_name} {l_name}".strip()
    else:
        full_name = f"ID: {fb.user_id}"

    # Xabar va mavzuni tozalaymiz
    safe_message = html.quote(fb.message)
    safe_subject = html.quote(fb.subject)

    full_text = (
        f"📝 <b>Murojaat tafsilotlari</b>\n\n"
        f"👤 <b>Kimdan:</b> {full_name}\n"
        f"📌 <b>Mavzu:</b> {safe_subject}\n"
        f"💬 <b>Xabar:</b>\n{safe_message}"
    )

    # Tugmalarni yig'amiz
    kb_buttons = [
        # 1-qator: Profilga o'tish tugmasi (URL tugma)
        [InlineKeyboardButton(text="👤 Profilni ochish", url=f"tg://user?id={fb.user_id}")],
        # 2-qator: Orqaga qaytish
        [InlineKeyboardButton(text="⬅️ Ro'yxatga qaytish", callback_data=f"feed_page_{current_page}")]
    ]

    keyboard = InlineKeyboardMarkup(inline_keyboard=kb_buttons)

    await call.message.edit_text(
        text=full_text,
        reply_markup=keyboard,
        parse_mode="HTML"
    )