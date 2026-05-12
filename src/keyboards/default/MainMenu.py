from aiogram.types import KeyboardButton, ReplyKeyboardMarkup
from aiogram.utils.keyboard import ReplyKeyboardBuilder
from src.database.branch_db import BranchDatabase


async def get_main_menu(branch_db: BranchDatabase) -> ReplyKeyboardMarkup:
    # 1. Bazadan barcha faol filiallarni olamiz
    branches = await branch_db.get_all_branches()

    builder = ReplyKeyboardBuilder()

    # Birinchi juftlik: Balans va Promokod
    builder.row(
        KeyboardButton(text="💳 Balans"),
        KeyboardButton(text="🎫 Promokod")
    )

    # Ikkinchi juftlik: Sozlamalar va Filiallar (Filiallar bo'lsa)
    if branches:
        builder.row(
            KeyboardButton(text="⚙️ Sozlamalar"),
            KeyboardButton(text="🏢 Filiallar")
        )
    else:
        # Filiallar yo'q bo'lsa, Sozlamalar o'zi bir qatorda chiqadi
        builder.row(KeyboardButton(text="⚙️ Sozlamalar"))

    # Uchinchi qator: Taklif va shikoyatlar (alohida)
    builder.row(KeyboardButton(text="💬 Taklif va shikoyatlar"))

    return builder.as_markup(resize_keyboard=True)