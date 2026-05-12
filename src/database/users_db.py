import asyncio
import logging
import os
import random
from datetime import datetime, timedelta, date
from aiogram.types import Message
import fdb
from sqlalchemy import BigInteger, String, Boolean, DateTime, Date, func, select, cast, or_, desc, Integer, ForeignKey, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

logger = logging.getLogger(__name__)

def get_progress_bar(current, total, width=10):
    """Oq-qora katakli progress bar yaratish"""
    percent = (current / total) * 100
    filled = int(width * current / total)
    bar = "⬜️" * filled + "⬛️" * (width - filled)
    return f"{bar} {percent:.1f}%"

# Barcha modellar uchun umumiy Base
class Base(DeclarativeBase):
    pass

# Foydalanuvchilar modeli
class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100), nullable=True)
    phone_number: Mapped[str] = mapped_column(String(20))
    birth_date: Mapped[date] = mapped_column(Date, nullable=True)
    balance: Mapped[int] = mapped_column(default=0, server_default="0")
    account_number: Mapped[str] = mapped_column(String(16), unique=True)
    is_seller: Mapped[bool] = mapped_column(Boolean, default=False)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    language: Mapped[str] = mapped_column(String(5), default='uz', server_default='uz')
    gbs_uid: Mapped[str] = mapped_column(String(255), unique=True, nullable=True)
    card_number: Mapped[str] = mapped_column(String(100), nullable=True)


class BirthdayLog(Base):
    __tablename__ = "birthday_log"

    id: Mapped[int] = mapped_column(primary_key=True)  # SERIAL avtomatik ishlaydi
    user_id: Mapped[int] = mapped_column(BigInteger)
    admin_id: Mapped[int] = mapped_column(BigInteger)
    amount: Mapped[int] = mapped_column(Integer)
    given_date: Mapped[date] = mapped_column(Date, server_default=func.current_date())

class Promocode(Base):
    __tablename__ = "promocodes"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    reward_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    max_uses: Mapped[int] = mapped_column(Integer, default=100)
    current_uses: Mapped[int] = mapped_column(Integer, default=0)
    expire_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    # Relationship: PromocodeUsage klassidagi 'promocode' property-siga bog'lanadi
    usages: Mapped[list["PromocodeUsage"]] = relationship(
        back_populates="promocode",
        cascade="all, delete-orphan"
    )

class PromocodeUsage(Base):
    __tablename__ = "promocode_usages"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    promocode_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("promocodes.id", ondelete="CASCADE"),
        nullable=False
    )
    used_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    # MANA SHU QATOR SIZDA YOKI XATO YOZILGAN, YOKI TUSHIB QOLGAN:
    # Bu 'Promocode' klassidagi 'usages' property-siga bog'lanadi
    promocode: Mapped["Promocode"] = relationship(back_populates="usages")

# Asosiy Database klassi
class Database:
    def __init__(self, config):
        # Postgres uchun
        self.engine = create_async_engine(
            url=f"postgresql+asyncpg://{config.db.user}:{config.db.password}@{config.db.host}:{config.db.port}/{config.db.database}",
            echo=False
        )
        self.session_maker = async_sessionmaker(bind=self.engine, class_=AsyncSession)

        # Firebird sozlamalarini saqlab qo'yamiz
        self.fb_config = {
            'dsn': config.fb.dsn,
            'user': config.fb.user,
            'password': config.fb.password,
            'charset': 'UTF8'
        }
        self.fb_dll = getattr(config.fb, 'dll_path', None)

    async def add_user(self, telegram_id: int, first_name: str, last_name: str,
                       phone_number: str, account_number: str,
                       birth_date: date, is_seller: bool = False):
        async with self.session_maker() as session:
            try:
                # session.begin() kontekst menejeri transactionni avtomatik boshlaydi
                async with session.begin():
                    new_user = User(
                        telegram_id=telegram_id,
                        first_name=first_name,
                        last_name=last_name,
                        phone_number=phone_number,
                        account_number=account_number,
                        birth_date=birth_date,  # Endi argumentdan keladi
                        is_seller=is_seller,
                        balance=0
                    )
                    session.add(new_user)
                # session.begin() ishlatilganda commit avtomatik bajariladi,
                # lekin session.commit() ni alohida yozish ham xato emas.
                return True
            except Exception as e:
                # logger.error(f"Xatolik: {e}") # Agar logger bo'lsa
                await session.rollback()
                return False

    async def create_tables(self):
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        logger.info("✅ Ma'lumotlar bazasi struktura nazoratidan o'tdi.")

    async def get_user(self, telegram_id: int):
        async with self.session_maker() as session:
            query = select(User).where(User.telegram_id == telegram_id)
            result = await session.execute(query)
            return result.scalar_one_or_none()

    async def disconnect(self):
        await self.engine.dispose()

    async def is_user_seller(self, telegram_id: int) -> bool:
        """Foydalanuvchi sotuvchi ekanligini tekshirish"""
        async with self.session_maker() as session:
            query = select(User.is_seller).where(User.telegram_id == telegram_id)
            result = await session.execute(query)
            is_seller = result.scalar_one_or_none()
            return bool(is_seller)

    async def update_user_balance(self, telegram_id: int, cashback_amount: int):
        """Foydalanuvchi balansiga keshbek qo'shish va saqlash"""
        async with self.session_maker() as session:
            try:
                # 1. Foydalanuvchini bazadan qidiramiz
                query = select(User).where(User.telegram_id == telegram_id)
                result = await session.execute(query)
                user = result.scalar_one_or_none()

                if user:
                    # 2. Mavjud balansga yangi keshbekni qo'shamiz
                    # cashback_amount float bo'lib kelsa, uni int ga o'giramiz (baza integer bo'lgani uchun)
                    user.balance += int(cashback_amount)

                    # 3. O'zgarishlarni bazaga tasdiqlaymiz (commit)
                    await session.commit()
                    logger.info(f"✅ User {telegram_id} balansi {cashback_amount} ga oshirildi.")
                    return True

                logger.warning(f"⚠️ User {telegram_id} topilmadi, balans yangilanmadi.")
                return False
            except Exception as e:
                # Xatolik bo'lsa orqaga qaytaramiz
                await session.rollback()
                logger.error(f"❌ Balansni yangilashda xatolik: {e}")
                return False

    async def get_stats(self):
        """Baza bo'yicha umumiy statistikani olish"""
        async with self.session_maker() as session:
            all_users = await session.execute(select(func.count(User.id)))
            admins = await session.execute(select(func.count(User.id)).where(User.is_admin == True))
            sellers = await session.execute(select(func.count(User.id)).where(User.is_seller == True))

            return {
                "total": all_users.scalar(),
                "admins": admins.scalar(),
                "sellers": sellers.scalar()
            }

    async def is_admin(self, telegram_id: int) -> bool:
        """Foydalanuvchi adminligini tekshirish"""
        async with self.session_maker() as session:
            query = select(User.is_admin).where(User.telegram_id == telegram_id)
            result = await session.execute(query)
            status = result.scalar_one_or_none()
            return bool(status)

    async def get_user(self, telegram_id: int):
        """Telegram ID orqali user olish"""
        async with self.session_maker() as session:
            query = select(User).where(User.telegram_id == telegram_id)
            result = await session.execute(query)
            return result.scalar_one_or_none()

    async def get_detailed_stats(self):
        async with self.session_maker() as session:
            now = datetime.now()

            # 1. Matnli statistikalar (o'zgarishsiz qoladi)
            one_hour_ago = now - timedelta(hours=1)
            one_week_ago = now - timedelta(weeks=1)
            one_month_ago = now - timedelta(days=30)

            h_count = await session.execute(select(func.count(User.id)).where(User.created_at >= one_hour_ago))
            w_count = await session.execute(select(func.count(User.id)).where(User.created_at >= one_week_ago))
            m_count = await session.execute(select(func.count(User.id)).where(User.created_at >= one_month_ago))
            total = await session.execute(select(func.count(User.id)))

            # 2. Grafik uchun oxirgi 12 oy ma'lumotlari (YANGILANDI)
            # created_at'ni YYYY-MM formatiga o'tkazib guruhlaymiz
            month_format = func.to_char(User.created_at, 'YYYY-MM')

            graph_query = await session.execute(
                select(
                    month_format.label('month_key'),
                    func.count(User.id).label('count')
                )
                .where(User.created_at >= now - timedelta(days=365))
                .group_by('month_key')
                .order_by('month_key')
            )
            graph_data = graph_query.all()

            return {
                "hour": h_count.scalar() or 0,
                "week": w_count.scalar() or 0,
                "month": m_count.scalar() or 0,
                "total": total.scalar() or 0,
                "graph": graph_data  # list of (month_key, count)
            }

    async def get_top_users_flexible(self):
        """
        Foydalanuvchilarni balansi bo'yicha kamayish tartibida oladi.
        Agar 10 tadan ko'p bo'lsa 10 ta, kam bo'lsa borini qaytaradi.
        """
        async with self.session_maker() as session:
            # Avval jami sonini bilib olamiz
            count_query = await session.execute(select(func.count(User.id)))
            total_count = count_query.scalar()

            # Eng ko'p balanslilarni limit bilan olamiz (Top 10)
            query = select(User).order_by(desc(User.balance)).limit(10)
            result = await session.execute(query)
            users = result.scalars().all()

            return users, total_count

    async def update_admin_role(self, identifier: str, status: bool):
        """Admin qo'shish yoki o'chirish (ID yoki Telefon orqali)"""
        async with self.session_maker() as session:
            try:
                # Faqat raqamlarni ajratib olamiz
                clean_id = "".join(filter(str.isdigit, identifier))
                if not clean_id: return None

                query = select(User).where(
                    or_(
                        cast(User.telegram_id, String) == clean_id,
                        User.phone_number.suffix(clean_id[-9:]) if len(clean_id) >= 9 else User.phone_number == clean_id
                    )
                )

                result = await session.execute(query)
                user = result.scalar_one_or_none()

                if user:
                    user.is_admin = status
                    await session.commit()
                    return user
                return None
            except Exception as e:
                await session.rollback()
                logger.error(f"Admin rolni yangilashda xato: {e}")
                return None


    async def update_seller_role(self, identifier: str, status: bool):
        """Sotuvchi qo'shish yoki o'chirish (ID yoki Telefon orqali)"""
        async with self.session_maker() as session:
            try:
                clean_id = "".join(filter(str.isdigit, identifier))
                if not clean_id: return None

                query = select(User).where(
                    or_(
                        cast(User.telegram_id, String).contains(clean_id),
                        User.phone_number.contains(clean_id[-9:])
                    )
                )
                result = await session.execute(query)
                user = result.scalar_one_or_none()

                if user:
                    user.is_seller = status
                    await session.commit()
                    return user
                return None
            except Exception as e:
                await session.rollback()
                logger.error(f"Sotuvchi rolni yangilashda xato: {e}")
                return None

    # --- QO'SHIMCHA FUNKSIYALAR ---

    async def get_all_admins(self):
        async with self.session_maker() as session:
            # is_admin ustuni True bo'lgan barcha foydalanuvchilarni olish
            query = select(User).where(User.is_admin == True)
            result = await session.execute(query)
            return result.scalars().all()

    async def get_user_by_phone_or_account(self, search_query: str):
        """Sotuvchilar mijozni topishi uchun"""
        async with self.session_maker() as session:
            clean_query = "".join(filter(str.isdigit, search_query))
            query = select(User).where(
                or_(
                    User.account_number == clean_query,
                    User.phone_number.contains(clean_query[-9:])
                )
            )
            result = await session.execute(query)
            return result.scalar_one_or_none()

    async def sync_gbs_clients(self, fb_config: dict, status_msg: Message = None, fast_mode: bool = False):
        """
        Firebird'dan ma'lumotlarni olib, Postgresga sinxronlash.
        fast_mode=True bo'lsa faqat oxirgi o'zgarishlarni tekshiradi.
        """
        # --- 1. DRAYVERNI YUKLASH ---
        dll_path = r"C:\Program Files\FirebirdServer_9b6e7ae5\fbclient.dll"
        if not os.path.exists(dll_path):
            dll_path = r"C:\Program Files\Firebird\Firebird_3_0\fbclient.dll"

        try:
            fdb.load_api(dll_path)
        except Exception as e:
            logger.error(f"❌ Firebird Client DLL yuklanmadi: {e}")
            return None

        fb_conn = None
        try:
            fb_conn = fdb.connect(**fb_config)
            cur = fb_conn.cursor()

            # Dinamik ustunlarni aniqlash (buni so'rovdan oldin qilish kerak)
            cur.execute("SELECT * FROM CLIENTS")
            all_cols = [desc[0].upper() for desc in cur.description]
            phone_col = next((c for c in ["PHONE", "TEL", "MOBILE"] if c in all_cols), "PHONE")
            card_col = next((c for c in ["CARD_NUMBER", "CARD", "DISCOUNT_CARD", "BARCODE"] if c in all_cols),
                            "CARD_NUMBER")

            # --- 2. SQL SO'ROVNI TANLASH ---
            if fast_mode:
                # Tezkor rejim: faqat oxirgi qo'shilgan/o'zgargan 50 ta mijoz
                query = f"SELECT FIRST 50 UID, NAME, {phone_col}, {card_col} FROM CLIENTS ORDER BY UID DESC"
            else:
                # To'liq rejim: barcha o'chirilmagan mijozlar
                query = f"SELECT UID, NAME, {phone_col}, {card_col} FROM CLIENTS WHERE IS_DELETED = False"

            cur.execute(query)
            fb_clients = cur.fetchall()

            # Jami soni (faqat progress bar uchun)
            total_count = len(fb_clients)
            if total_count == 0:
                return 0

            # --- 3. POSTGRESGA SINXRONLASH ---
            async with self.session_maker() as session:
                sync_count = 0
                for client in fb_clients:
                    raw_name = client[1] or "Noma'lum"

                    # Ism va Familiyani ajratish
                    name_parts = raw_name.strip().split(maxsplit=1)
                    f_name = name_parts[0]
                    l_name = name_parts[1] if len(name_parts) > 1 else ""

                    # UID dan hisob raqam
                    uid_str = str(client[0])
                    acc_num = "".join(filter(str.isdigit, uid_str))[:16]
                    if not acc_num:
                        import random
                        acc_num = ''.join(random.choices("0123456789", k=16))

                    # UPSERT (Insert or Update)
                    sql = text("""
                        INSERT INTO users (gbs_uid, first_name, last_name, phone_number, card_number, account_number, is_seller, is_admin)
                        VALUES (:uid, :f_name, :l_name, :phone, :card, :acc, false, false)
                        ON CONFLICT (gbs_uid) DO UPDATE SET
                            first_name = EXCLUDED.first_name,
                            last_name = EXCLUDED.last_name,
                            phone_number = EXCLUDED.phone_number,
                            card_number = EXCLUDED.card_number
                    """)

                    await session.execute(sql, {
                        "uid": uid_str, "f_name": f_name, "l_name": l_name,
                        "phone": client[2] or "", "card": client[3] or "", "acc": acc_num
                    })

                    sync_count += 1

                    # Progress bar (faqat status_msg bo'lsa va fast_mode bo'lmasa ko'rsatgan ma'qul)
                    if status_msg and not fast_mode and sync_count % 50 == 0:
                        bar = get_progress_bar(sync_count, total_count)
                        try:
                            await status_msg.edit_text(
                                f"⏳ <b>To'liq sinxronizatsiya...</b>\n\n{bar}\n📦 {sync_count} / {total_count}",
                                parse_mode="HTML"
                            )
                            await asyncio.sleep(0.05)
                        except:
                            pass

                await session.commit()
                return sync_count

        except Exception as e:
            logger.error(f"❌ Sinxronizatsiya xatosi: {e}")
            return None
        finally:
            if fb_conn: fb_conn.close()

    async def clear_and_set_tiers(self, fb_config: dict):
        fb_conn = None
        try:
            # 1. Firebird ulanishi va savdo summalarini hisoblash
            fb_conn = fdb.connect(**fb_config)
            cur = fb_conn.cursor()
            sql_gbs = """
                SELECT 
                    CLIENT_UID, 
                    SUM(TOTAL_SUM) as total_spent 
                FROM DOCUMENTS 
                WHERE IS_DELETED = False AND CLIENT_UID IS NOT NULL
                GROUP BY CLIENT_UID
            """
            cur.execute(sql_gbs)
            fb_results = cur.fetchall()

            # 2. PostgreSQLda ma'lumotlarni yangilash
            async with self.session_maker() as session:
                async with session.begin():
                    processed_count = 0
                    for client_uid, total_spent in fb_results:
                        # Keshbek darajasi mantiqi (O'zingizga moslang)
                        # Masalan: 1 mln gacha 1%, 5 mln gacha 3%, undan ko'p bo'lsa 5%
                        new_percent = 1
                        if total_spent >= 5000000:
                            new_percent = 5
                        elif total_spent >= 1000000:
                            new_percent = 3

                        # User jadvalini yangilaymiz (gbs_uid orqali bog'langan)
                        # cashback_percent ustuni User modelida bo'lishi kerak
                        update_sql = text("""
                            UPDATE users 
                            SET cashback_percent = :percent 
                            WHERE gbs_uid = :uid
                        """)

                        await session.execute(update_sql, {
                            "percent": new_percent,
                            "uid": str(client_uid)
                        })
                        processed_count += 1

                await session.commit()
                return processed_count

        except Exception as e:
            logger.error(f"❌ Tiers yangilashda xatolik: {e}")
            return None
        finally:
            if fb_conn:
                fb_conn.close()

    async def link_telegram_to_gbs_user(self, phone_number: str, telegram_id: int):
        """GBS dan kelgan (telegram_id si yo'q) foydalanuvchini TG hisobiga bog'lash"""
        async with self.session_maker() as session:
            try:
                # 1. Raqam bo'yicha qidiramiz (oxirgi 9 ta raqam bo'yicha tekshirish xavfsizroq)
                clean_phone = "".join(filter(str.isdigit, phone_number))[-9:]
                query = select(User).where(User.phone_number.contains(clean_phone))
                result = await session.execute(query)
                user = result.scalar_one_or_none()

                if user:
                    # Agar foydalanuvchi bor bo'lsa va telegram_id hali bog'lanmagan bo'lsa
                    if not user.telegram_id:
                        user.telegram_id = telegram_id
                        await session.commit()
                        return user
                    return user  # Allaqachon bog'langan
                return None
            except Exception as e:
                await session.rollback()
                return None

    async def get_gbs_user_data(self, fb_config: dict, gbs_uid: str):
        """Firebird bazasidan bitta foydalanuvchining balansini olish"""
        fb_conn = None
        try:
            fb_conn = fdb.connect(**fb_config)
            cur = fb_conn.cursor()
            # O'z GBS bazangizdagi ustun nomlarini (SUMMA yoki BALANCE) tekshiring
            cur.execute("SELECT NAME, SUMMA FROM CLIENTS WHERE UID = ?", (gbs_uid,))
            row = cur.fetchone()
            if row:
                return {"name": row[0], "balance": row[1] or 0}
            return None
        except Exception as e:
            logger.error(f"GBS dan ma'lumot olishda xato: {e}")
            return None
        finally:
            if fb_conn: fb_conn.close()