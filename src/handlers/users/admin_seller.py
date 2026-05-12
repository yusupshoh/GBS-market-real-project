import re
import io
import asyncio
from datetime import datetime, timedelta
import pandas as pd
import matplotlib.pyplot as plt
from aiogram import Router, F, Bot
from aiogram.filters import state
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, InlineKeyboardButton, InlineKeyboardMarkup, CallbackQuery, BufferedInputFile
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select
from src.database.branch_db import BranchDatabase
from src.database.cashback_db import CashbackDB
from src.database.channel_db import ChannelDB, logger
from src.database.group_db import GroupDB
from src.database.users_db import Database, User
from src.keyboards.default.adminMenu import channel_group, admin_seller, static, adminMenuPlus, branchs
from src.states.channel_states import ChannelStates
from src.states.group_states import GroupStates
from src.states.admin_states import AdminMgmtStates, BranchStates, CashbackSetupStates, DiscountStates

router = Router()

FB_CONFIG = {
    'dsn': '127.0.0.1:C:/ProgramData/F-Lab/GBS.Market/6/main.fdb',
    'user': 'SYSDBA',
    'password': 'masterkey',
    'charset': 'UTF8'
}

UZB_MONTHS = {
    1: "Yan",
    2: "Fev",
    3: "Mar",
    4: "Apr",
    5: "May",
    6: "Iyun",
    7: "Iyul",
    8: "Avg",
    9: "Sen",
    10: "Okt",
    11: "Noy",
    12: "Dek"
}

def extract_coords(text: str):
    pattern = r"([-+]?\d{1,2}\.\d+),\s*([-+]?\d{1,3}\.\d+)"
    match = re.search(pattern, text)
    if match:
        return float(match.group(1)), float(match.group(2))
    return None


@router.message(F.text == "🔄 GBS dan kontaktlarni olish")
async def sync_button_handler(message: Message, db: Database):
    is_admin = await db.is_admin(message.from_user.id)
    if not is_admin:
        await message.answer("❌ Bu funksiya faqat adminlar uchun!")
        return


    status_msg = await message.answer(
        "⏳ <b>Firebird bazasi bilan aloqa o'rnatilmoqda...</b>\n"
        "Iltimos, kutib turing.",
        parse_mode="HTML"
    )

    try:
        result = await db.sync_gbs_clients(FB_CONFIG, status_msg=status_msg)

        if result is not None:
            # Yakuniy natijani ko'rsatish
            await status_msg.edit_text(
                f"✅ <b>Sinxronizatsiya muvaffaqiyatli yakunlandi!</b>\n\n"
                f"👥 <b>{result}</b> ta mijoz bazada yangilandi.\n"
                f"🕒 Yakunlangan vaqt: <code>{datetime.now().strftime('%H:%M:%S')}</code>",
                parse_mode="HTML"
            )
        else:
            await status_msg.edit_text(
                "❌ <b>Xatolik yuz berdi!</b>\n\n"
                "GBS market bazasi, drayver (DLL) yoki tarmoq aloqasini tekshiring.",
                parse_mode="HTML"
            )

    except Exception as e:
        await status_msg.edit_text(f"⚠️ <b>Kutilmagan xatolik:</b>\n<code>{str(e)}</code>", parse_mode="HTML")

@router.message(F.text == "⚙️ Bot sozlamalari")
async def keng_panel(message: Message, db: Database):
    if not await db.is_admin(message.from_user.id):
        return

    await message.answer(
        "Mana yana sozlamalar",
        reply_markup=adminMenuPlus
    )

@router.message(F.text == "Filiallar boshqaruvi")
async def branch_panel(message: Message, db: Database):
    # 1. Adminlikni tekshirish
    if not await db.is_admin(message.from_user.id):
        return

    await message.answer("Filiallarni qo'shish va o'chirish", reply_markup=branchs)

@router.message(F.text == "📊 Statistikalar")
async def show_stats(message: Message, db: Database):
    # 1. Adminlikni tekshirish
    if not await db.is_admin(message.from_user.id):
        return

    await message.answer("Nimani statistikasini ko'rmoqchisiz, tanlang", reply_markup=static)


@router.message(F.text == "⚙️ Keshbek sozlamalari")
async def view_cashback_tiers(message: Message, cashback_db: CashbackDB, db: Database):
    if not await db.is_admin(message.from_user.id): return

    tiers = await cashback_db.get_all_tiers()

    msg = "📊 <b>Amaldagi keshbek darajalari:</b>\n\n"
    if not tiers:
        msg += "⚠️ Hozircha hech qanday daraja belgilanmagan."
    else:
        for t in tiers:
            max_val = f"{t.max_amount:,}" if t.max_amount else "Cheksiz"
            msg += f"🔹 {t.min_amount:,} - {max_val} so'm ➡️ <b>{int(t.percent * 100)}%</b>\n"

    msg += ("\n✍️ Yangi darajalarni kiritish uchun pastdagi formatda yuboring:\n"
            "<code>min-max-foiz</code> ko'rinishida, har birini yangi qatordan.\n\n"
            "<b>Namuna:</b>\n"
            "<code>0-500000-2</code>\n"
            "<code>500001-2000000-3</code>\n"
            "<code>2000001-0-5</code> (0 - cheksiz degani)")

    await message.answer(msg, parse_mode="HTML")
    await state.set_state(CashbackSetupStates.waiting_for_tiers)


# --- 2. YANGI SOZLAMALARNI SAQLASH ---
@router.message(CashbackSetupStates.waiting_for_tiers)
async def process_new_tiers(message: Message, state: FSMContext, db: Database):
    lines = message.text.split('\n')
    new_tiers = []

    try:
        for line in lines:
            parts = line.split('-')
            if len(parts) != 3: continue

            min_amt = int(parts[0].strip())
            max_amt = int(parts[1].strip())
            percent = float(parts[2].strip()) / 100

            # Agar max_amt 0 bo'lsa, uni None (cheksiz) deb olamiz
            max_amt = None if max_amt == 0 else max_amt

            new_tiers.append({
                "min_amount": min_amt,
                "max_amount": max_amt,
                "percent": percent
            })

        if not new_tiers:
            raise ValueError("Ma'lumot topilmadi")

        # Bazani tozalab yangilarini yozish
        await db.clear_and_set_tiers(new_tiers)

        await message.answer("✅ <b>Keshbek sozlamalari muvaffaqiyatli yangilandi!</b>", parse_mode="HTML")
        await state.clear()

    except Exception as e:
        await message.answer("❌ <b>Format xato!</b> Qaytadan urinib ko'ring.\nNamuna: <code>0-500000-2</code>")


@router.message(F.text == "📊 Foydalanuvchi statistikasi")
async def user_stats_visual_with_names_handler(message: Message, db: Database):
    if not await db.is_admin(message.from_user.id):
        return
    data = await db.get_detailed_stats()

    buf = None
    if data['graph']:
        try:
            # 2. Grafikni tayyorlash
            # Oxirgi 12 oy uchun kalitlar (YYYY-MM)
            end_date = datetime.now()
            all_months = []
            for i in range(12):
                d = end_date - timedelta(days=i * 30)
                all_months.append(d.strftime('%Y-%m'))
            all_months.reverse()  # Eskidan yangiga tartiblash

            # Bazadan kelgan ma'lumotlar
            db_df = pd.DataFrame(data['graph'], columns=['month_key', 'Soni'])

            # Bo'sh oylarni to'ldirish (Merge)
            df = pd.DataFrame({'month_key': all_months})
            df = df.merge(db_df, on='month_key', how='left').fillna(0)
            df['Soni'] = df['Soni'].astype(int)

            # Oylarning nomini yasash
            def get_month_name(month_key):
                y, m = map(int, month_key.split('-'))
                return f"{UZB_MONTHS[m]} '{str(y)[2:]}"

            df['Oy Nomi'] = df['month_key'].apply(get_month_name)

            # 3. Chizish
            plt.figure(figsize=(10, 6))
            plt.plot(df['Oy Nomi'], df['Soni'], marker='o', linestyle='-', color='#007bff', linewidth=2)
            plt.fill_between(df['Oy Nomi'], df['Soni'], color='#007bff', alpha=0.1)

            # Nuqtalar ustiga raqam qo'yish
            for i, val in enumerate(df['Soni']):
                if val >= 0:
                    plt.text(i, val + 0.1, str(val), ha='center', fontweight='bold')

            plt.title('Oxirgi 12 oylik o\'sish dinamikasi', fontsize=14, pad=15)
            plt.xticks(rotation=45)
            plt.grid(True, axis='y', linestyle='--', alpha=0.7)
            plt.tight_layout()

            # Xotiraga saqlash
            buf = io.BytesIO()
            plt.savefig(buf, format='png')
            buf.seek(0)
            plt.close()

        except Exception as e:
            # datetime.now() xatosi aynan shu blokda ro'y berayotgan edi
            logger.error(f"Grafik chizishda xato: {e}")
            buf = None

    # 4. Xabarni yuborish
    text = (
        "📊 <b>Foydalanuvchilar statistikasi</b>\n\n"
        f"👥 Jami obunachilar: <b>{data['total']} ta</b>\n"
        f"🕒 Oxirgi 1 soatda: <b>+{data['hour']}</b>\n"
        f"📅 Oxirgi 1 haftada: <b>+{data['week']}</b>\n"
        f"📆 Oxirgi 1 oyda: <b>+{data['month']}</b>\n\n"
        "📈 <i>Grafikda oylik o'sish ko'rsatilgan.</i>"
    )

    if buf:
        photo = BufferedInputFile(buf.read(), filename="stats.png")
        await message.answer_photo(photo=photo, caption=text, parse_mode="HTML")
    else:
        await message.answer(text, parse_mode="HTML")


@router.message(F.text == "📊 Eng ko'p keshbeklar egalari")
async def top_cashback_visual_handler(message: Message, db: Database):
    if not await db.is_admin(message.from_user.id):
        return

    # 1. Ma'lumotlarni bazadan olish
    users, total = await db.get_top_users_flexible()

    if not users:
        return await message.answer("📭 Foydalanuvchilar bazasi bo'sh.")

    # --- Grafik qismi (oldingi kod bilan bir xil) ---
    buf = None
    if len(users) > 1:
        try:
            data = [{"Ism": u.first_name[:10], "Balans": u.balance} for u in users]
            df = pd.DataFrame(data)
            plt.figure(figsize=(10, 6))
            plt.title('Keshbek bo\'yicha TOP Foydalanuvchilar', fontsize=14, fontweight='bold')
            bars = plt.bar(df['Ism'], df['Balans'], color='#28a745')
            plt.xticks(rotation=30)
            plt.tight_layout()
            buf = io.BytesIO()
            plt.savefig(buf, format='png', dpi=100)
            buf.seek(0)
            plt.close()
        except Exception as e:
            buf = None

    # 2. Matn va Inline Tugmalar yasash
    builder = InlineKeyboardBuilder()

    list_count = len(users)
    text = f"🏆 <b>TOP {list_count} Foydalanuvchi</b>\n"
    text += "________________________________\n\n"

    for i, user in enumerate(users, 1):
        full_name = f"{user.first_name} {user.last_name}" if user.last_name else user.first_name
        formatted_balance = "{:,}".format(user.balance).replace(",", " ")
        medal = "🥇" if i == 1 else "🥈" if i == 2 else "🥉" if i == 3 else "👤"

        # Matnli ro'yxat
        text += (
            f"{medal} {i}-o'rin: <b>{full_name}</b>\n"
            f"💰 Balans: <b>{formatted_balance} so'm</b>\n"
            f"🆔 ID: <code>{user.telegram_id}</code>\n"
            f"--------------------------------\n"
        )

        # Tugmalarni qo'shish (Har bir qatorda 5 tadan raqam)
        builder.add(InlineKeyboardButton(
            text=str(i),
            url=f"tg://user?id={user.telegram_id}")
        )

    # Tugmalarni qatorlarga tekislash (masalan, bir qatorda 5 tadan)
    builder.adjust(5)

    # 3. Yuborish
    if buf:
        photo = BufferedInputFile(buf.read(), filename="top.png")
        await message.answer_photo(
            photo=photo,
            caption=text,
            parse_mode="HTML",
            reply_markup=builder.as_markup()
        )
    else:
        await message.answer(
            text=text,
            parse_mode="HTML",
            reply_markup=builder.as_markup()
        )


@router.message(F.text == "📬 Reklama yoki e'lon yuborish")
async def cmd_broadcast(message: Message, state: FSMContext, db: Database):
    if not await db.is_admin(message.from_user.id):
        return

    await message.answer(
        "<b>Reklama mazmunini yuboring...</b>\n\n"
        "Bu xabar (rasm, video, matn, premium emoji) barcha foydalanuvchilarga qanday bo'lsa shunday yetib boradi.",
        parse_mode="HTML"
    )
    await state.set_state(AdminMgmtStates.waiting_for_ad_content)


# --- 2. Kontentni qabul qilish va tarqatish ---
@router.message(AdminMgmtStates.waiting_for_ad_content)
async def process_broadcast(message: Message, state: FSMContext, db: Database):
    # Bazadan barcha userlarni olamiz (faqat telegram_id'lar ro'yxati)
    async with db.session_maker() as session:
        result = await session.execute(select(User.telegram_id))
        users = result.scalars().all()

    sent_count = 0
    error_count = 0

    status_msg = await message.answer(f"⏳ Tarqatish boshlandi: 0/{len(users)}")

    await state.clear()  # Jarayon boshlanganda stateni tozalaymiz

    for user_id in users:
        try:
            # copy_message - har qanday turdagi xabarni (premium emoji bo'lsa ham) nusxalaydi
            await message.copy_to(chat_id=user_id)
            sent_count += 1

            # Har 20 ta xabarda statusni yangilab turish (Telegram flood limitga tushmaslik uchun)
            if sent_count % 20 == 0:
                try:
                    await status_msg.edit_text(f"⏳ Jarayon: {sent_count}/{len(users)}")
                except:
                    pass

            # Telegram cheklovlaridan qochish uchun kichik pauza
            await asyncio.sleep(0.05)

        except Exception:
            error_count += 1

    await message.answer(
        f"✅ <b>Reklama yakunlandi!</b>\n\n"
        f"👤 Qabul qildi: <b>{sent_count} ta</b>\n"
        f"🚫 Bloklagan/Xato: <b>{error_count} ta</b>",
        parse_mode="HTML"
    )

@router.message(F.text == "Kanal va guruhlar")
async def channel_group_handler(message: Message, db: Database):
    # 1. Adminlikni tekshirish
    is_admin = await db.is_admin(message.from_user.id)

    if is_admin:
        await message.answer(
            "Kanal va guruhni majburiy obuna qilmoqchi bo'lsangiz, \n"
            "quyidagi menyudan foydalanishingiz mumkin 👇",
            reply_markup=channel_group
        )
    else:
        await message.answer("❌ Kechirasiz, bu bo'lim faqat adminlar uchun!")


@router.message(F.text == "Admin va sotuvchilar")
async def admin_seller_handler(message: Message, db: Database):
    # 2. Adminlikni tekshirish
    is_admin = await db.is_admin(message.from_user.id)

    if is_admin:
        await message.answer(
            "Sotuvchi yoki admin qo'shish va o'chirish ishlari uchun, \n"
            "quyidagi menyudan foydalanishingiz mumkin 👇",
            reply_markup=admin_seller
        )
    else:
        await message.answer("❌ Kechirasiz, bu bo'lim faqat adminlar uchun!")


@router.message(F.text == "Kanal qo'shish")
async def start_add_channel(message: Message, state: FSMContext):
    await message.answer(
        "📢 <b>Kanal qo'shish bosqichi:</b>\n\n"
        "1. Avval botni kanalga <b>admin</b> qilib qo'shing.\n"
        "2. Keyin kanal havolasini yuboring:",
        parse_mode="HTML"
    )
    await state.set_state(ChannelStates.waiting_for_channel_info)


@router.message(ChannelStates.waiting_for_channel_info)
async def process_channel_info(message: Message, state: FSMContext, bot: Bot, channel_db: ChannelDB):
    input_data = message.text.strip()

    # 1. Havola bo'lsa, undan ID yoki username ajratib olish
    # t.me/username yoki https://t.me/joinchat/... kabi
    chat_identifier = input_data
    if "t.me/" in input_data:
        chat_identifier = "@" + input_data.split("t.me/")[1].replace("/", "")

    try:
        # 2. Telegramdan kanal ma'lumotlarini olish
        chat = await bot.get_chat(chat_identifier)

        if chat.type not in ["channel", "supergroup"]:
            return await message.answer("❌ Bu havola/ID kanal yoki guruhga tegishli emas!")

        # 3. Turini aniqlash (Username bo'lsa - Public, bo'lmasa - Private)
        channel_type = "public" if chat.username else "private"
        invite_link = f"https://t.me/{chat.username}" if chat.username else chat.invite_link

        # Agar shaxsiy kanal bo'lsa va invite_link bo'lmasa, bot admin bo'lishi shart
        if not invite_link:
            return await message.answer("❌ Bot kanalga admin emas yoki 'Taklif havolalari' ruxsati berilmagan!")

        # 4. Bazaga saqlash
        success = await channel_db.add_channel(
            telegram_id=chat.id,
            invite_link=invite_link,
            title=chat.title,
            channel_type=channel_type,
            short_id=chat.username or str(chat.id).replace("-100", "")  # Qisqa ID sifatida username yoki oddiy raqam
        )

        if success:
            await message.answer(
                f"✅ <b>Kanal muvaffaqiyatli qo'shildi!</b>\n\n"
                f"📌 <b>Nomi:</b> {chat.title}\n"
                f"🆔 <b>ID:</b> <code>{chat.id}</code>\n"
                f"🌐 <b>Turi:</b> {channel_type.capitalize()}\n"
                f"🔗 <b>Havola:</b> {invite_link}",
                parse_mode="HTML"
            )
            await state.clear()
        else:
            await message.answer("❌ Bu kanal allaqachon bazada mavjud!")

    except Exception as e:
        logger.error(f"Kanalni tekshirishda xato: {e}")
        await message.answer(
            "❌ <b>Xatolik yuz berdi!</b>\n\n"
            "Ehtimoliy sabablar:\n"
            "- Bot kanalga admin qilinmagan.\n"
            "- Ma'lumot noto'g'ri kiritilgan.\n"
            "Iltimos, botni admin qilib, qaytadan ID yoki link yuboring.",
            parse_mode="HTML"
        )


@router.message(F.text == "Kanal o'chirish")
async def show_channels_to_delete(message: Message, channel_db: ChannelDB):
    """Bazadagi barcha kanallarni o'chirish uchun ro'yxat qilib chiqaradi"""
    channels = await channel_db.get_active_channels()

    if not channels:
        return await message.answer("📭 Bazada majburiy obuna kanallari mavjud emas.")

    buttons = []
    for ch in channels:
        # Har bir kanal uchun alohida qatorda tugma (Nomi va ID-si bilan)
        buttons.append([
            InlineKeyboardButton(
                text=f"❌ {ch.title} ({ch.short_id})",
                callback_data=f"del_ch_{ch.telegram_id}"
            )
        ])

    # Bekor qilish tugmasi
    buttons.append([InlineKeyboardButton(text="⬅️ Bekor qilish", callback_data="cancel_delete")])

    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

    await message.answer(
        "🗑 <b>O'chirmoqchi bo'lgan kanalingizni tanlang:</b>\n\n"
        "<i>Diqqat: Tugmani bosishingiz bilan kanal majburiy obunadan olib tashlanadi!</i>",
        reply_markup=keyboard,
        parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("del_ch_"))
async def process_delete_channel(call: CallbackQuery, channel_db: ChannelDB):
    # Telegram ID ni callback_data dan ajratib olamiz
    target_id = int(call.data.split("_")[2])

    # Kanalni bazadan o'chirish
    success = await channel_db.delete_channel(target_id)

    if success:
        await call.answer("✅ Kanal o'chirildi", show_alert=True)
        # Ro'yxatni yangilash uchun qaytadan funksiyani chaqiramiz yoki xabarni tahrirlaymiz
        channels = await channel_db.get_active_channels()

        if not channels:
            await call.message.edit_text("📭 Hamma kanallar o'chirildi. Ro'yxat bo'sh.")
            return

        # Yangilangan ro'yxatni yig'ish
        buttons = []
        for ch in channels:
            buttons.append([
                InlineKeyboardButton(
                    text=f"❌ {ch.title} ({ch.short_id})",
                    callback_data=f"del_ch_{ch.telegram_id}"
                )
            ])
        buttons.append([InlineKeyboardButton(text="⬅️ Bekor qilish", callback_data="cancel_delete")])

        await call.message.edit_text(
            "🗑 <b>Kanal o'chirildi. Yana birortasini o'chirasizmi?</b>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
            parse_mode="HTML"
        )
    else:
        await call.answer("❌ Xatolik: Kanal topilmadi yoki allaqachon o'chirilgan.", show_alert=True)


@router.callback_query(F.data == "cancel_delete")
async def cancel_delete_handler(call: CallbackQuery):
    await call.message.edit_text("🚫 O'chirish jarayoni bekor qilindi.")
    await call.answer()


@router.message(F.text == "Guruh qo'shish")
async def start_add_group(message: Message, state: FSMContext):
    await message.answer(
        "👥 <b>Guruh qo'shish bosqichi:</b>\n\n"
        "1. Botni guruhga <b>admin</b> qilib qo'shing.\n"
        "2. Guruhni havolasini yuboring \n\n"
        "Eslatma ❗ \nAgar botni admin qilmasangiz yoki guruhga qo'shmasangiz noto'g'ri ishlashi mumkin",
        parse_mode="HTML"
    )
    await state.set_state(GroupStates.waiting_for_group_info)


@router.message(GroupStates.waiting_for_group_info)
async def process_group_info(message: Message, state: FSMContext, bot: Bot, group_db: GroupDB):
    input_data = message.text.strip()

    # Havoladan tozalash
    chat_identifier = input_data
    if "t.me/" in input_data:
        chat_identifier = "@" + input_data.split("t.me/")[1].replace("/", "")

    try:
        chat = await bot.get_chat(chat_identifier)

        if chat.type not in ["group", "supergroup"]:
            return await message.answer("❌ Bu havola/ID guruhga tegishli emas!")

        # Taklif havolasini olish (Bot admin bo'lsa)
        invite_link = chat.invite_link
        if not invite_link and chat.username:
            invite_link = f"https://t.me/{chat.username}"

        if not invite_link:
            return await message.answer("❌ Bot guruhda admin emas yoki 'Link yaratish' ruxsati yo'q!")

        # Bazaga saqlash
        success = await group_db.add_group(
            telegram_id=chat.id,
            invite_link=invite_link,
            title=chat.title,
            short_name=chat.username or str(chat.id).replace("-100", "")
        )

        if success:
            await message.answer(
                f"✅ <b>Guruh muvaffaqiyatli qo'shildi!</b>\n\n"
                f"📌 <b>Nomi:</b> {chat.title}\n"
                f"🆔 <b>ID:</b> <code>{chat.id}</code>\n"
                f"🔗 <b>Havola:</b> {invite_link}",
                parse_mode="HTML"
            )
            await state.clear()
        else:
            await message.answer("❌ Bu guruh allaqachon bazada mavjud!")

    except Exception as e:
        logger.error(f"Guruhni tekshirishda xato: {e}")
        await message.answer("❌ Xatolik! Bot guruhda admin ekanligini tekshiring.")


@router.message(F.text == "Guruh o'chirish")
async def show_groups_to_delete(message: Message, group_db: GroupDB):
    groups = await group_db.get_active_groups()

    if not groups:
        return await message.answer("📭 Bazada majburiy a'zolik guruhlari mavjud emas.")

    buttons = []
    for gr in groups:
        buttons.append([
            InlineKeyboardButton(
                text=f"🗑 {gr.title}",
                callback_data=f"del_gr_{gr.telegram_id}"
            )
        ])

    buttons.append([InlineKeyboardButton(text="⬅️ Bekor qilish", callback_data="cancel_delete")])

    await message.answer(
        "🗑 <b>O'chirmoqchi bo'lgan guruhingizni tanlang:</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("del_gr_"))
async def process_delete_group(call: CallbackQuery, group_db: GroupDB):
    target_id = int(call.data.split("_")[2])
    success = await group_db.delete_group(target_id)

    if success:
        await call.answer("✅ Guruh o'chirildi", show_alert=True)
        groups = await group_db.get_active_groups()
        if not groups:
            await call.message.edit_text("📭 Hamma guruhlar o'chirildi.")
            return

        buttons = [[InlineKeyboardButton(text=f"🗑 {gr.title}", callback_data=f"del_gr_{gr.telegram_id}")] for gr in  groups]
        buttons.append([InlineKeyboardButton(text="⬅️ Bekor qilish", callback_data="cancel_delete")])

        await call.message.edit_text(
            "🗑 <b>Guruh o'chirildi. Yana birortasini o'chirasizmi?</b>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
        )
    else:
        await call.answer("❌ Xatolik yuz berdi", show_alert=True)


@router.message(F.text == "Admin qo'shish")
async def cmd_add_admin(message: Message, state: FSMContext, db: Database):
    if not await db.is_admin(message.from_user.id):
        return
    await message.answer(
        "➕ <b>Yangi admin tayinlash</b>\n\n"
        "Foydalanuvchining <b>ID</b> raqamini raqamini yuboring:",
        parse_mode="HTML"
    )
    await state.set_state(AdminMgmtStates.waiting_for_add_admin_id)

@router.message(AdminMgmtStates.waiting_for_add_admin_id)
async def process_add_admin(message: Message, state: FSMContext, db: Database):
    user = await db.update_admin_role(message.text, status=True)
    if user:
        await message.answer(
            f"✅ <b>{user.first_name}</b> (ID: <code>{user.telegram_id}</code>) muvaffaqiyatli <b>Admin</b> qilindi.",
            parse_mode="HTML"
        )
    else:
        await message.answer("❌ Foydalanuvchi topilmadi. ID yoki telefonni tekshirib qaytadan yuboring.")
    await state.clear()

# --- Admin o'chirish ---
@router.message(F.text == "Admin o'chirish")
async def cmd_remove_admin(message: Message, state: FSMContext, db: Database):
    if not await db.is_admin(message.from_user.id):
        return
    await message.answer(
        "➖ <b>Adminlikni olib tashlash</b>\n\n"
        "Foydalanuvchining <b>ID</b> raqamini yuboring:",
        parse_mode="HTML"
    )
    await state.set_state(AdminMgmtStates.waiting_for_remove_admin_id)

@router.message(AdminMgmtStates.waiting_for_remove_admin_id)
async def process_remove_admin(message: Message, state: FSMContext, db: Database):
    user = await db.update_admin_role(message.text, status=False)
    if user:
        await message.answer(f"✅ <b>{user.first_name}</b> adminlikdan olib tashlandi.", parse_mode="HTML")
    else:
        await message.answer("❌ Foydalanuvchi topilmadi.")
    await state.clear()

# ================= SOTUVCHILARNI BOSHQARISH =================

# --- Sotuvchi Qo'shish ---
@router.message(F.text == "Sotuvchi qo'shish")
async def cmd_add_seller(message: Message, state: FSMContext, db: Database):
    if not await db.is_admin(message.from_user.id):
        return
    await message.answer(
        "👨‍💼 <b>Yangi sotuvchi tayinlash</b>\n\n"
        "Foydalanuvchining <b>ID</b> raqamini yuboring:",
        parse_mode="HTML"
    )
    await state.set_state(AdminMgmtStates.waiting_for_add_seller_id)

@router.message(AdminMgmtStates.waiting_for_add_seller_id)
async def process_add_seller(message: Message, state: FSMContext, db: Database):
    user = await db.update_seller_role(message.text, status=True)
    if user:
        await message.answer(
            f"✅ <b>{user.first_name}</b> (ID: <code>{user.telegram_id}</code>) muvaffaqiyatli <b>Sotuvchi</b> qilindi.",
            parse_mode="HTML"
        )
    else:
        await message.answer("❌ Foydalanuvchi topilmadi.")
    await state.clear()

# --- Sotuvchi o'chirish ---
@router.message(F.text == "Sotuvchi o'chirish")
async def cmd_remove_seller(message: Message, state: FSMContext, db: Database):
    if not await db.is_admin(message.from_user.id):
        return
    await message.answer(
        "🗑 <b>Sotuvchini o'chirish</b>\n\n"
        "Foydalanuvchining <b>ID</b> raqamini yuboring:",
        parse_mode="HTML"
    )
    await state.set_state(AdminMgmtStates.waiting_for_remove_seller_id)

@router.message(AdminMgmtStates.waiting_for_remove_seller_id)
async def process_remove_seller(message: Message, state: FSMContext, db: Database):
    user = await db.update_seller_role(message.text, status=False)
    if user:
        await message.answer(f"✅ <b>{user.first_name}</b> sotuvchilikdan olib tashlandi.", parse_mode="HTML")
    else:
        await message.answer("❌ Foydalanuvchi topilmadi.")
    await state.clear()


@router.message(F.text == "Filial qo'shish")
async def cmd_add_branch(message: Message, state: FSMContext, db: Database):
    if not await db.is_admin(message.from_user.id): return

    await message.answer("🏢 <b>Filial nomini kiriting:</b>\n<i>(Masalan: Chilonzor filiali)</i>")
    await state.set_state(BranchStates.waiting_for_name)


# 2. Nomni qabul qilish
@router.message(BranchStates.waiting_for_name)
async def process_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text)
    await message.answer(
        "🏠 <b>Filial manzili haqida matnli ma'lumot yuboring:</b>\n<i>(Masalan: Mo'ljal: Korzinka yonida)</i>")
    await state.set_state(BranchStates.waiting_for_address)


# 3. Manzilni qabul qilish
@router.message(BranchStates.waiting_for_address)
async def process_address(message: Message, state: FSMContext):
    await state.update_data(address=message.text)
    await message.answer(
        "📍 <b>Filial lokatsiyasini yuboring:</b>\n\n"
        "Siz quyidagilardan birini yuborishingiz mumkin:\n"
        "1. Telegram orqali <code>Location</code>\n"
        "2. Google Maps linki\n"
        "3. Yandex Map linki\n"
    )
    await state.set_state(BranchStates.waiting_for_location)


# 4. Lokatsiyani qayta ishlash (Matn yoki Location obyekt)
@router.message(BranchStates.waiting_for_location)
async def process_location(message: Message, state: FSMContext, branch_db: BranchDatabase):
    lat, lon = None, None

    # Agar Telegram Location yuborilgan bo'lsa
    if message.location:
        lat = message.location.latitude
        lon = message.location.longitude

    # Agar matn yoki link yuborilgan bo'lsa
    elif message.text:
        coords = extract_coords(message.text)
        if coords:
            lat, lon = coords

    if lat and lon:
        data = await state.get_data()
        success = await branch_db.add_branch(
            name=data['name'],
            lat=lat,
            lon=lon,
            address=data['address']
        )

        if success:
            await message.answer(
                f"✅ <b>Filial saqlandi!</b>\n\n"
                f"🏢 Nomi: {data['name']}\n"
                f"🏠 Manzil: {data['address']}\n"
                f"📍 Koordinatalar: {lat}, {lon}"
            )
            await state.clear()
        else:
            await message.answer("❌ Bazaga saqlashda xatolik yuz berdi.")
    else:
        await message.answer(
            "⚠️ <b>Lokatsiya aniqlanmadi!</b>\n\n"
            "Iltimos, haqiqiy lokatsiya yuboring yoki linkni to'g'riligini tekshiring."
        )


@router.message(F.text == "Filial o'chirish")
async def cmd_delete_branch_visual(message: Message, db: Database, branch_db: BranchDatabase):
    # 1. Adminlikni tekshirish
    if not await db.is_admin(message.from_user.id):
        return

    # 2. Filiallarni olish
    branches = await branch_db.get_all_branches()

    if not branches:
        return await message.answer("📭 <b>Hozircha filiallar qo'shilmagan.</b>", parse_mode="HTML")

    # 3. Ro'yxatni shakllantirish
    text = "🗑 <b>Filialni o'chirish bo'limi</b>\n"
    text += "________________________________\n\n"

    builder = InlineKeyboardBuilder()

    for i, branch in enumerate(branches, 1):
        # Matn qismi
        text += (
            f"{i}. 🏢 <b>{branch.name}</b>\n"
            f"📍 Manzil: <i>{branch.address or 'Kiritilmagan'}</i>\n"
            f"--------------------------------\n"
        )

        # Tugma qismi (Raqamli inline tugmalar)
        builder.add(InlineKeyboardButton(
            text=str(i),
            callback_data=f"conf_del_{branch.id}")
        )

    text += "\n⚠️ <i>O'chirmoqchi bo'lgan filialingiz tartib raqamini bosing:</i>"

    # Tugmalarni har qatorda 5 tadan qilib tekislash
    builder.adjust(5)

    await message.answer(
        text=text,
        reply_markup=builder.as_markup(),
        parse_mode="HTML"
    )


# 4. O'chirishni qayta ishlash (Callback)
@router.callback_query(F.data.startswith("conf_del_"))
async def process_branch_deletion(callback: CallbackQuery, branch_db: BranchDatabase):
    branch_id = int(callback.data.split("_")[2])

    # Filialni o'chirishdan oldin nomini olish (bildirishnoma uchun)
    branch = await branch_db.get_branch_by_id(branch_id)

    if not branch:
        await callback.answer("❌ Filial allaqachon o'chirilgan yoki topilmadi.")
        return

    success = await branch_db.delete_branch(branch_id)

    if success:
        await callback.answer(f"✅ {branch.name} o'chirildi!", show_alert=True)
        # Ro'yxatni yangilash yoki xabarni o'chirish
        await callback.message.delete()
        await callback.message.answer(
            "🗑 Filial muvaffaqiyatli o'chirildi. Yangilangan ro'yxat uchun tugmani qayta bosing.")
    else:
        await callback.answer("❌ Xatolik yuz berdi.")

