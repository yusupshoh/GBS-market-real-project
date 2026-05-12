import logging
from sqlalchemy import String, Boolean, Float, select, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column
from datetime import datetime
from sqlalchemy import func, DateTime
from .users_db import Base  # Umumiy Base klassini import qilamiz

logger = logging.getLogger(__name__)


# --- Filial modeli ---
class Branch(Base):
    __tablename__ = "branches"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    address: Mapped[str] = mapped_column(String, nullable=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


# --- Filiallar bilan ishlash klassi ---
class BranchDatabase:
    def __init__(self, session_maker):
        self.session_maker = session_maker

    async def add_branch(self, name: str, lat: float, lon: float, address: str = None):
        """Yangi filial qo'shish"""
        async with self.session_maker() as session:
            try:
                new_branch = Branch(
                    name=name,
                    latitude=lat,
                    longitude=lon,
                    address=address
                )
                session.add(new_branch)
                await session.commit()
                logger.info(f"✅ Yangi filial qo'shildi: {name}")
                return True
            except Exception as e:
                await session.rollback()
                logger.error(f"❌ Filial qo'shishda xato: {e}")
                return False

    async def get_all_branches(self):
        """Barcha faol filiallarni olish"""
        async with self.session_maker() as session:
            try:
                query = select(Branch).where(Branch.is_active == True).order_by(Branch.id)
                result = await session.execute(query)
                return result.scalars().all()
            except Exception as e:
                logger.error(f"❌ Filiallarni olishda xato: {e}")
                return []

    async def get_branch_by_id(self, branch_id: int):
        """ID bo'yicha filialni topish"""
        async with self.session_maker() as session:
            query = select(Branch).where(Branch.id == branch_id)
            result = await session.execute(query)
            return result.scalar_one_or_none()

    async def delete_branch(self, branch_id: int):
        """Filialni bazadan butunlay o'chirish"""
        async with self.session_maker() as session:
            try:
                query = delete(Branch).where(Branch.id == branch_id)
                await session.execute(query)
                await session.commit()
                logger.info(f"🗑 Filial o'chirildi: ID {branch_id}")
                return True
            except Exception as e:
                await session.rollback()
                logger.error(f"❌ Filialni o'chirishda xato: {e}")
                return False

    async def toggle_branch_status(self, branch_id: int):
        """Filialni o'chirmasdan, holatini o'zgartirish (Faol/Nofaol)"""
        async with self.session_maker() as session:
            try:
                branch = await self.get_branch_by_id(branch_id)
                if branch:
                    branch.is_active = not branch.is_active
                    await session.commit()
                    return True
                return False
            except Exception as e:
                await session.rollback()
                return False