import logging
from datetime import datetime, date, timedelta

from sqlalchemy import select, delete, Column, BigInteger, Float, Integer
from sqlalchemy.sql.functions import user

from .users_db import Base, PromocodeUsage, User, Promocode, BirthdayLog

logger = logging.getLogger(__name__)


class CashbackTier(Base):
    __tablename__ = "cashback_settings"

    id = Column(Integer, primary_key=True)
    min_amount = Column(BigInteger, nullable=False)
    max_amount = Column(BigInteger, nullable=True)  # NULL bo'lsa cheksiz
    percent = Column(Float, nullable=False)


class CashbackDB:
    def __init__(self, session_maker):
        self.session_maker = session_maker

    async def get_all_tiers(self):
        """Barcha keshbek oraliqlarini tartib bilan olish"""
        async with self.session_maker() as session:
            query = select(CashbackTier).order_by(CashbackTier.min_amount.asc())
            result = await session.execute(query)
            return result.scalars().all()

    async def update_tier(self, min_amt, max_amt, percent):
        """Yangi oraliq qo'shish yoki yangilash"""
        async with self.session_maker() as session:
            new_tier = CashbackTier(min_amount=min_amt, max_amount=max_amt, percent=percent)
            session.add(new_tier)
            await session.commit()
            return True

    async def clear_all_tiers(self):
        """Barcha oraliqlarni o'chirish (qayta sozlash uchun)"""
        async with self.session_maker() as session:
            await session.execute(delete(CashbackTier))
            await session.commit()

    async def get_percent_for_amount(self, amount: int):
        """Berilgan summaga mos keladigan foizni aniqlash"""
        async with self.session_maker() as session:
            # Summa oraliqqa tushishini tekshirish: min <= amount AND (max >= amount OR max IS NULL)
            query = select(CashbackTier.percent).where(
                (CashbackTier.min_amount <= amount) &
                ((CashbackTier.max_amount >= amount) | (CashbackTier.max_amount == None))
            )
            result = await session.execute(query)
            percent = result.scalar()
            return percent if percent is not None else 0.01

    async def update_user_balance(self, telegram_id: int, amount: int):
        async with self.session_maker() as session:
            try:
                async with session.begin():
                    query = select(User).where(User.telegram_id == telegram_id).with_for_update()
                    result = await session.execute(query)
                    user = result.scalar_one_or_none()
                    if user:
                        user.balance += int(amount)
                        return True
                    return False
            except Exception as e:
                logger.error(f"Balans xatosi: {e}")
                return False

    async def get_user_by_account(self, account_number: str):
        """Hisob raqami orqali foydalanuvchini topish"""
        async with self.session_maker() as session:
            query = select(User).where(User.account_number == account_number)
            result = await session.execute(query)
            return result.scalar_one_or_none()

    # 2. Foydalanuvchi bu kodni oldin ishlatganmi?
    async def check_promo_usage(self, user_id: int, promo_id: int):
        """Oldin ishlatilganini tekshirish"""
        async with self.session_maker() as session:
            query = select(PromocodeUsage).where(
                PromocodeUsage.user_id == user_id,
                PromocodeUsage.promocode_id == promo_id
            )
            result = await session.execute(query)
            return result.scalar() is not None

    # 3. Promokodni muvaffaqiyatli ishlatish (Balansni oshirish + Log yozish)
    async def use_promocode(self, user_id: int, promo_code_str: str):
        """
        Promokodni tekshirish, ishlatish va foydalanuvchi balansini yangilash.
        Barcha amallar bitta tranzaksiya ichida bajariladi.
        """
        async with self.session_maker() as session:
            try:
                # 1. Tranzaksiyani boshlaymiz
                async with session.begin():
                    now = datetime.now()

                    # 2. Promokodni bazadan qidirish va uni bloklash (with_for_update)
                    # Bu parallel so'rovlar kelganda xatolik bo'lmasligini ta'minlaydi
                    p_query = select(Promocode).where(
                        Promocode.code == promo_code_str
                    ).with_for_update()

                    result = await session.execute(p_query)
                    promo = result.scalar_one_or_none()

                    # a) Promokod mavjudligini tekshirish
                    if not promo:
                        return False, "❌ Bunday promokod mavjud emas."

                    # b) Muddati o'tmaganini tekshirish
                    if promo.expire_at < now:
                        return False, "⏳ Promokodning amal qilish muddati tugagan."

                    # c) Limit tugamaganini tekshirish
                    if promo.current_uses >= promo.max_uses:
                        return False, "🚫 Bu promokodning ishlatilish limiti tugagan."

                    # 3. Foydalanuvchi ushbu promokodni oldin ishlatganini tekshirish
                    usage_q = select(PromocodeUsage).where(
                        PromocodeUsage.user_id == user_id,
                        PromocodeUsage.promocode_id == promo.id
                    )
                    usage_exists = (await session.execute(usage_q)).scalar_one_or_none()

                    if usage_exists:
                        return False, "⚠️ Siz bu promokodni allaqachon ishlatgansiz."

                    # 4. Foydalanuvchini topish va balansini oshirish
                    u_query = select(User).where(
                        User.telegram_id == user_id
                    ).with_for_update()

                    user_result = await session.execute(u_query)
                    user = user_result.scalar_one_or_none()

                    if not user:
                        return False, "👤 Foydalanuvchi topilmadi."

                    # --- ASOSIY AMALLAR ---
                    # Foydalanuvchi balansiga pul qo'shish
                    user.balance += promo.reward_amount

                    # Promokod ishlatilish sonini 1 taga oshirish
                    promo.current_uses += 1

                    # Tarix jadvaliga (logs) yozib qo'yish
                    new_usage = PromocodeUsage(
                        user_id=user_id,
                        promocode_id=promo.id
                    )
                    session.add(new_usage)
                    # ----------------------

                    # Tranzaksiya muvaffaqiyatli tugashi (commit avtomatik blok oxirida bo'ladi)
                    return True, f"🎉 Muvaffaqiyatli! Balansingizga {promo.reward_amount:,} so'm bonus qo'shildi."

            except Exception as e:
                # Agar biror joyda xato bo'lsa, hamma amal bekor qilinadi (rollback)
                logger.error(f"use_promocode xatosi: {e}")
                return False, "🛠 Tizimda xatolik yuz berdi. Keyinroq qayta urinib ko'ring."

    async def get_promocode(self, code: str):
        async with self.session_maker() as session:
            now = datetime.now()
            query = select(Promocode).where(
                Promocode.code == code,
                Promocode.expire_at > now,
                Promocode.current_uses < Promocode.max_uses
            )
            result = await session.execute(query)
            return result.scalar_one_or_none()

    async def mark_promo_used(self, user_id: int, promo_id: int):
        async with self.session_maker() as session:
            try:
                # session.begin() o'rniga aniqroq yondashuv:
                promo = await session.get(Promocode, promo_id)
                if promo:
                    promo.current_uses += 1

                    new_usage = PromocodeUsage(
                        user_id=user_id,
                        promocode_id=promo_id
                    )
                    session.add(new_usage)
                    await session.commit()  # commit borligiga ishonch hosil qiling
                    return True
            except Exception as e:
                await session.rollback()
                logger.error(f"❌ mark_promo_used xatosi: {e}")
                return False

    async def is_birthday_bonus_given(self, user_id: int):
        async with self.session_maker() as session:
            today = date.today()
            query = select(BirthdayLog).where(
                BirthdayLog.user_id == user_id,
                BirthdayLog.given_date == today
            )
            result = await session.execute(query)
            return result.scalar() is not None

    async def add_birthday_log(self, user_id: int, admin_id: int, amount: int):
        async with self.session_maker() as session:
            async with session.begin():
                log = BirthdayLog(user_id=user_id, admin_id=admin_id, amount=amount)
                session.add(log)
                return True

    async def create_promocode(self, code: str, reward: int, limit: int):
        async with self.session_maker() as session:
            try:
                # 7 kundan keyin tugaydigan qilib yaratish
                expire_date = datetime.now() + timedelta(days=7)
                new_promo = Promocode(
                    code=code,
                    reward_amount=reward,
                    max_uses=limit,
                    current_uses=0,
                    expire_at=expire_date
                )
                session.add(new_promo)
                await session.commit()  # Tasdiqlash shart!
                return True
            except Exception as e:
                await session.rollback()
                logger.error(f"Promokod yaratishda xato: {e}")
                return False

    async def use_promocode_safe(self, user_id: int, code: str) -> tuple[bool, str]:
        """
        Promokodni tekshirish, ishlatish va balansni oshirish - hammasi bitta tranzaksiyada.
        Qaytaradi: (Muvaffaqiyat, Xabar matni)
        """
        async with self.session_maker() as session:
            try:
                # 1. Promokodni qidiramiz va bloklaymiz (with_for_update)
                now = datetime.now()
                query = select(Promocode).where(
                    Promocode.code == code,
                    Promocode.expire_at > now
                ).with_for_update()

                result = await session.execute(query)
                promo = result.scalar_one_or_none()

                if not promo:
                    return False, "❌ Promokod topilmadi yoki muddati o'tgan."

                if promo.current_uses >= promo.max_uses:
                    return False, "🚫 Bu promokodning limiti tugagan."

                # 2. Foydalanuvchi oldin ishlatganini tekshiramiz
                usage_query = select(PromocodeUsage).where(
                    PromocodeUsage.user_id == user_id,
                    PromocodeUsage.promocode_id == promo.id
                )
                usage_result = await session.execute(usage_query)
                if usage_result.scalar_one_or_none():
                    return False, "⚠️ Siz bu promokodni allaqachon ishlatgansiz!"

                # 3. Foydalanuvchini topamiz va balansini oshiramiz
                user_query = select(User).where(User.telegram_id == user_id).with_for_update()
                user_res = await session.execute(user_query)
                user = user_res.scalar_one_or_none()

                if not user:
                    return False, "👤 Foydalanuvchi topilmadi."

                # Amallarni bajaramiz
                user.balance += promo.reward_amount
                promo.current_uses += 1

                # Tarixga yozamiz
                new_usage = PromocodeUsage(user_id=user_id, promocode_id=promo.id)
                session.add(new_usage)

                # HAMMASINI BITTA COMMITDA TASDIQLAYMIZ
                await session.commit()
                return True, f"🎉 Tabriklaymiz! {promo.reward_amount:,} so'm bonus qo'shildi!"

            except Exception as e:
                await session.rollback()
                logger.error(f"❌ Promokod ishlatishda xato: {e}")
                return False, "🛠 Tizimda xatolik yuz berdi. Keyinroq urunib ko'ring."