import logging
from typing import Any, Awaitable, Callable, Dict
from aiogram import BaseMiddleware, Bot
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton
from src.database.channel_db import ChannelDB
from src.database.group_db import GroupDB
from src.database.users_db import Database

logger = logging.getLogger(__name__)


class CheckSubscriptionMiddleware(BaseMiddleware):
    async def __call__(
            self,
            handler: Callable[[Message, Dict[str, Any]], Awaitable[Any]],
            event: Message,
            data: Dict[str, Any]
    ) -> Any:
        if not isinstance(event, Message):
            return await handler(event, data)

        channel_db: ChannelDB = data.get("channel_db")
        group_db: GroupDB = data.get("group_db")
        db: Database = data.get("db")
        bot: Bot = data.get("bot")
        user_id = event.from_user.id

        # 1. ADMINLARNI TEKSHIRMAYMIZ
        if await db.is_admin(user_id):
            return await handler(event, data)

        # 2. BAZADAN KERAKLI CHATLARNI OLAMIZ
        active_channels = await channel_db.get_active_channels()
        active_groups = await group_db.get_active_groups()
        all_required = list(active_channels) + list(active_groups)

        if not all_required:
            return await handler(event, data)

        # 3. OBUNANI TEKSHIRISH
        not_subscribed = []

        # A'zolikni tasdiqlaydigan statuslar ro'yxati
        ALLOWED_STATUSES = ['member', 'administrator', 'creator', 'restricted']

        for item in all_required:
            try:
                member = await bot.get_chat_member(chat_id=item.telegram_id, user_id=user_id)
                # Agar status ruxsat berilganlar orasida bo'lmasa, demak a'zo emas
                if member.status not in ALLOWED_STATUSES:
                    not_subscribed.append(item)
            except Exception as e:
                # Agar bot kanalga admin bo'lmasa, bu xato beradi!
                logger.error(f"❌ XATO: Bot {item.title} kanalida admin emas yoki kanal topilmadi: {e}")
                # Xavfsizlik uchun a'zo emas deb hisoblaymiz
                not_subscribed.append(item)

        # 4. AGAR A'ZO BO'LMAGANLAR BO'LSA
        if not_subscribed:
            buttons = []
            for item in not_subscribed:
                buttons.append([InlineKeyboardButton(text=f"➕ {item.title}", url=item.invite_link)])

            buttons.append([InlineKeyboardButton(text="✅ Obunani tekshirish", callback_data="check_subs")])

            # Bu yerda .answer() o'rniga .reply() ishlatsangiz xabar aniqroq ko'rinadi
            return await event.answer(
                "⚠️ <b>Botdan foydalanish uchun quyidagilarga obuna bo'lishingiz shart!</b>\n"
                "Obuna bo'lib, keyin 'Obunani tekshirish' tugmasini bosing.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
                parse_mode="HTML"
            )

        # Hamma obunalar TASDIQLANSA, handlerga o'tadi
        return await handler(event, data)