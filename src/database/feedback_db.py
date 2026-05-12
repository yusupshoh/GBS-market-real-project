import logging
from datetime import datetime
from sqlalchemy import BigInteger, Boolean, DateTime, Text, ForeignKey, String, func, select, join
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

# users_db dagi Base ni import qilamiz (Jadvallar bog'lanishi uchun shart!)
from src.database.users_db import Base, User

logger = logging.getLogger(__name__)

class Feedback(Base):
    __tablename__ = "feedbacks"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.telegram_id"))
    subject: Mapped[str] = mapped_column(String(100), nullable=True)
    message: Mapped[str] = mapped_column(Text)
    is_accepted: Mapped[bool] = mapped_column(Boolean, nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

class FeedbackDB:
    def __init__(self, session_maker: async_sessionmaker[AsyncSession]):
        self.session_maker = session_maker

    async def add_feedback(self, user_id: int, subject: str, message_text: str):
        """Feedbackni bazaga qo'shish"""
        async with self.session_maker() as session:
            try:
                feedback = Feedback(
                    user_id=user_id,
                    subject=subject,
                    message=message_text
                )
                session.add(feedback)
                await session.commit()
                return True
            except Exception as e:
                await session.rollback()
                logger.error(f"❌ FeedbackDB xatosi: {e}")
                return False

    async def get_all_feedbacks(self):
        """Barcha murojaatlarni ro'yxat qilib olish"""
        async with self.session_maker() as session:
            # Oxirgi tushgan xabarlar tepada chiqishi uchun created_at bo'yicha tartiblaymiz
            query = select(Feedback).order_by(Feedback.created_at.desc())
            result = await session.execute(query)
            return result.scalars().all()

    async def get_feedback_by_id(self, feedback_id: int):
        """ID bo'yicha aniq bir murojaatni olish"""
        async with self.session_maker() as session:
            query = select(Feedback).where(Feedback.id == feedback_id)
            result = await session.execute(query)
            return result.scalar_one_or_none()

    async def get_all_feedbacks_with_users(self):
        """Murojaatlarni foydalanuvchi ma'lumotlari bilan birga olish"""
        async with self.session_maker() as session:
            # Feedback va User jadvallarini telegram_id orqali bog'laymiz
            query = (
                select(Feedback, User.first_name, User.last_name)
                .join(User, Feedback.user_id == User.telegram_id)
                .order_by(Feedback.created_at.desc())
            )
            result = await session.execute(query)
            # Natijani ro'yxat ko'rinishida qaytaramiz
            return result.all()