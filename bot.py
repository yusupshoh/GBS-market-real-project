import asyncio
import logging
import pytz
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties

from config.config import Config, load_config
from src.database.branch_db import BranchDatabase
from src.database.users_db import Database
from src.database.feedback_db import FeedbackDB
from src.database.channel_db import ChannelDB
from src.database.group_db import GroupDB
from src.database.cashback_db import CashbackDB

# Middleware va Handlerlar
from src.middlewares.check_sub import CheckSubscriptionMiddleware
from src.handlers.users import start, cashback, feedback, admin_seller, discount

# Scheduler funksiyalarini import qilish
from src.utils.scheduler import check_birthdays

logger = logging.getLogger(__name__)


# --- 🔄 AVTOMATIK SINXRONIZATSIYA FUNKSIYASI ---
async def auto_sync_gbs(db: Database, config: Config):
    """
    Har 10 daqiqada Firebird bazasini Postgres bilan
    sinxronizatsiya qilish (orqa fonda ishlaydi).
    """
    logger.info("🔄 GBS bazasi bilan avtomatik sinxronizatsiya boshlandi...")
    try:
        # FB_CONFIG ni konfiguratsiyadan olamiz
        fb_config = {
            'dsn': config.fb.dsn,  # Masalan: 'localhost:C:/GBS/MAIN.FDB'
            'user': config.fb.user,
            'password': config.fb.password,
            'charset': 'UTF8'
        }

        # db.sync_gbs_clients metodini chaqiramiz (status_msg=None, chunki bu avto-vazifa)
        result = await db.sync_gbs_clients(fb_config)

        if result is not None:
            logger.info(f"✅ Avto-sinxronizatsiya yakunlandi: {result} ta mijoz yangilandi.")
        else:
            logger.warning("⚠️ Avto-sinxronizatsiya amalga oshmadi (Metod None qaytardi).")

    except Exception as e:
        logger.error(f"❌ Avto-sinxronizatsiyada kutilmagan xatolik: {e}")


async def main():
    # 1. Loglarni sozlash
    logging.basicConfig(
        level=logging.INFO,
        format="%(filename)s:%(lineno)d #%(levelname)-8s "
               "[%(asctime)s] - %(name)s - %(message)s",
    )

    logger.info("Bot ishga tushirilmoqda...")

    # 2. Konfiguratsiyani yuklash
    try:
        config: Config = load_config()
    except Exception as e:
        logger.error(f"Konfiguratsiyani yuklashda xatolik: {e}")
        return

    # 3. Ma'lumotlar bazasini sozlash
    db = Database(config)
    feedback_db_obj = FeedbackDB(db.session_maker)
    channel_db_obj = ChannelDB(db.session_maker)
    group_db_obj = GroupDB(db.session_maker)
    branch_db_obj = BranchDatabase(db.session_maker)
    cashback_db_obj = CashbackDB(db.session_maker)

    try:
        await db.create_tables()
        logger.info("✅ Ma'lumotlar bazasi jadvallari tayyor.")
    except Exception as e:
        logger.critical(f"Ma'lumotlar bazasi bilan ishlashda kritik xatolik: {e}")
        return

    # 4. Bot va Dispatcher
    default_props = DefaultBotProperties(parse_mode="HTML")
    bot = Bot(token=config.tg_bot.token, default=default_props)
    dp = Dispatcher()

    # 5. Handlerlarga obyektlarni uzatish
    dp["db"] = db
    dp["config"] = config  # FB_CONFIG uchun kerak
    dp["feedback_db"] = feedback_db_obj
    dp["channel_db"] = channel_db_obj
    dp["group_db"] = group_db_obj
    dp["branch_db"] = branch_db_obj
    dp["cashback_db"] = cashback_db_obj

    # 6. Routerlarni ulash
    dp.include_router(start.router)
    dp.include_router(cashback.router)
    dp.include_router(feedback.router)
    dp.include_router(admin_seller.router)
    dp.include_router(discount.router)

    dp.message.outer_middleware(CheckSubscriptionMiddleware())

    # --- 🕒 SCHEDULER SOZLAMALARI ---
    uzb_tz = pytz.timezone('Asia/Tashkent')
    scheduler = AsyncIOScheduler(timezone=uzb_tz)

    # 1-vazifa: Har kuni soat 09:00 da tug'ilgan kunlarni tabriklash
    scheduler.add_job(
        check_birthdays,
        trigger="cron",
        hour=9,
        minute=0,
        args=[bot, db]
    )

    # 2-vazifa: Har 10 daqiqada GBS bazasini avtomatik yangilash
    scheduler.add_job(
        auto_sync_gbs,
        trigger="interval",
        minutes=10,
        args=[db, config]
    )

    scheduler.start()
    logger.info("⏰ Scheduler vazifalari yuklandi: Tug'ilgan kun (09:00) va GBS avto-sync (10 min).")
    # -------------------------------

    # 7. Eski xabarlarni tozalash va Polling
    await bot.delete_webhook(drop_pending_updates=True)

    try:
        logger.info("🚀 Bot muvaffaqiyatli ishga tushdi!")
        await dp.start_polling(bot)
    except Exception as e:
        logger.error(f"❌ Polling davomida xatolik yuz berdi: {e}")
    finally:
        logger.info("📴 Bot to'xtatilmoqda...")
        scheduler.shutdown()
        await db.disconnect()
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Bot foydalanuvchi tomonidan to'xtatildi")