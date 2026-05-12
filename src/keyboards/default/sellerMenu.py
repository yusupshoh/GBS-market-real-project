from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

sellerMenu = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="💳 Keshbek berish"),
            KeyboardButton(text="📥 Murojaatlar")
        ]
    ],
    resize_keyboard=True
)