import logging
from datetime import datetime
from typing import Sequence, Optional, Union
from sqlalchemy import BigInteger, String, Boolean, DateTime, func, select, delete, or_
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.database.users_db import Base

logger = logging.getLogger(__name__)


class MandatoryChannel(Base):
    __tablename__ = "mandatory_channels"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    short_id: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=True)
    invite_link: Mapped[str] = mapped_column(String(255))
    channel_type: Mapped[str] = mapped_column(String(20), default="public")  # public/private
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class ChannelDB:
    def __init__(self, session_maker: async_sessionmaker[AsyncSession]):
        self.session_maker = session_maker

    async def add_channel(self, telegram_id: int, invite_link: str,
                          short_id: Optional[str] = None,
                          title: Optional[str] = None,
                          channel_type: str = "public") -> bool:
        """Yangi kanal qo'shish (Short ID va Type bilan)"""
        async with self.session_maker() as session:
            try:
                new_channel = MandatoryChannel(
                    telegram_id=telegram_id,
                    short_id=short_id,
                    title=title,
                    invite_link=invite_link,
                    channel_type=channel_type
                )
                session.add(new_channel)
                await session.commit()
                return True
            except Exception as e:
                await session.rollback()
                logger.error(f"❌ ChannelDB.add_channel xatosi: {e}")
                return False

    async def get_channel(self, identifier: Union[int, str]) -> Optional[MandatoryChannel]:
        """
        Kanalni xohlagan parametr orqali topish:
        Bazadagi ID (int), Telegram ID (int) yoki Short ID (str)
        """
        async with self.session_maker() as session:
            if isinstance(identifier, int):
                # Agar musbat va kichik bo'lsa bazadagi ID, manfiy bo'lsa Telegram ID
                if identifier > 0 and identifier < 1_000_000:
                    query = select(MandatoryChannel).where(MandatoryChannel.id == identifier)
                else:
                    query = select(MandatoryChannel).where(MandatoryChannel.telegram_id == identifier)
            else:
                query = select(MandatoryChannel).where(MandatoryChannel.short_id == identifier)

            result = await session.execute(query)
            return result.scalar_one_or_none()

    async def get_active_channels(self) -> Sequence[MandatoryChannel]:
        """Barcha faol majburiy kanallarni olish"""
        async with self.session_maker() as session:
            query = select(MandatoryChannel).where(MandatoryChannel.is_active == True)
            result = await session.execute(query)
            return result.scalars().all()

    async def delete_channel(self, identifier: Union[int, str]) -> bool:
        """Kanalni xohlagan ID orqali o'chirish"""
        async with self.session_maker() as session:
            try:
                target = await self.get_channel(identifier)
                if target:
                    await session.delete(target)
                    await session.commit()
                    return True
                return False
            except Exception as e:
                await session.rollback()
                logger.error(f"❌ ChannelDB.delete_channel xatosi: {e}")
                return False

    async def update_invite_link(self, telegram_id: int, new_link: str) -> bool:
        """Kanal linkini yangilash (shaxsiy kanallar uchun muhim)"""
        async with self.session_maker() as session:
            try:
                channel = await self.get_channel(telegram_id)
                if channel:
                    channel.invite_link = new_link
                    await session.commit()
                    return True
                return False
            except Exception as e:
                await session.rollback()
                return False