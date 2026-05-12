import logging
from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from src.database.users_db import Database

logger = logging.getLogger(__name__)


async def check_birthdays(bot: Bot, db: Database):
    """Bugun tug'ilgan kuni bo'lgan foydalanuvchilarni adminlarga bildirish"""
    try:
        # 1. Bugun tug'ilganlarni bazadan olish
        birthday_users = await db.get_today_birthdays()

        if not birthday_users:
            logger.info("Bugun tug'ilgan kuni bo'lgan foydalanuvchilar yo'q.")
            return

        # 2. Bazadagi barcha adminlarni olish
        admins = await db.get_all_admins()

        if not admins:
            logger.warning("Vazifa bajarilmadi: Bazada birorta ham admin topilmadi!")
            return

        # 3. Har bir tug'ilgan kun egasi uchun adminlarga xabar yuborish
        for user in birthday_users:
            text = (
                f"🥳 <b>Bugun tug'ilgan kun!</b>\n\n"
                f"👤 Mijoz: <b>{user.first_name} {user.last_name or ''}</b>\n"
                f"📞 Tel: <code>{user.phone_number}</code>\n"
                f"💳 Hisob: <code>{user.account_number}</code>\n\n"
                f"🎁 Bonus berish uchun pastdagi tugmani bosing:"
            )

            # Bonus berish tugmasi
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text="🎁 Bonus berish",
                    callback_data=f"give_gift_{user.account_number}"
                )]
            ])

            for admin in admins:
                try:
                    await bot.send_message(
                        chat_id=admin.telegram_id,
                        text=text,
                        reply_markup=kb,
                        parse_mode="HTML"
                    )
                except Exception as send_error:
                    logger.error(f"Admin {admin.telegram_id}ga xabar yuborishda xato: {send_error}")

    except Exception as e:
        logger.error(f"check_birthdays vazifasida kutilmagan xato: {e}")