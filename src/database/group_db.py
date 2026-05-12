import logging
from datetime import datetime
from typing import Sequence, Optional, Union
from sqlalchemy import BigInteger, String, Boolean, DateTime, func, select, delete
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.database.users_db import Base

logger = logging.getLogger(__name__)


class MandatoryGroup(Base):
    __tablename__ = "mandatory_groups"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    short_name: Mapped[str] = mapped_column(String(50), unique=True, nullable=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=True)
    invite_link: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class GroupDB:
    def __init__(self, session_maker: async_sessionmaker[AsyncSession]):
        self.session_maker = session_maker

    async def add_group(self, telegram_id: int, invite_link: str,
                        short_name: Optional[str] = None,
                        title: Optional[str] = None) -> bool:
        """Yangi guruhni majburiy obunaga qo'shish"""
        async with self.session_maker() as session:
            try:
                new_group = MandatoryGroup(
                    telegram_id=telegram_id,
                    short_name=short_name,
                    title=title,
                    invite_link=invite_link
                )
                session.add(new_group)
                await session.commit()
                return True
            except Exception as e:
                await session.rollback()
                logger.error(f"❌ GroupDB.add_group xatosi: {e}")
                return False

    async def get_active_groups(self) -> Sequence[MandatoryGroup]:
        """Barcha faol majburiy guruhlarni olish"""
        async with self.session_maker() as session:
            query = select(MandatoryGroup).where(MandatoryGroup.is_active == True)
            result = await session.execute(query)
            return result.scalars().all()

    async def delete_group(self, telegram_id: int) -> bool:
        """Guruhni o'chirish"""
        async with self.session_maker() as session:
            try:
                query = delete(MandatoryGroup).where(MandatoryGroup.telegram_id == telegram_id)
                await session.execute(query)
                await session.commit()
                return True
            except Exception as e:
                await session.rollback()
                return False