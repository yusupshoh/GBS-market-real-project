from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

mainMenu = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="💳 Balans"),
            KeyboardButton(text="⚙️ Sozlamalar"),
        ],
        [
            KeyboardButton(text="🏢 Filiallar"),
        ],
        [
            KeyboardButton(text="💬 Taklif va shikoyatlar")
        ]
    ]
)