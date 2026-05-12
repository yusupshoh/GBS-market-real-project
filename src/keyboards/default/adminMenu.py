from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

adminMenu = ReplyKeyboardMarkup(
	keyboard=[
        [
            KeyboardButton(text="💳 Cashback"),
            KeyboardButton(text="🎁 Chegirma")
        ],
        [
            KeyboardButton(text="📬 Reklama yoki e'lon yuborish")
        ],
		[
			KeyboardButton(text="📊 Statistikalar"),
        ],
        [
            KeyboardButton(text="⚙️ Bot sozlamalari")
        ],
        [
            KeyboardButton(text="⚙️ Keshbek sozlamalari")
        ]
	],
	resize_keyboard=True
)

adminMenuPlus = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="Kanal va guruhlar"),
        ],
        [
            KeyboardButton(text="Admin va sotuvchilar")
        ],
        [
            KeyboardButton(text="Filiallar boshqaruvi")
        ]
    ],
    resize_keyboard=True
)

static = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="📊 Foydalanuvchi statistikasi"),
        ],
        [
            KeyboardButton(text="📊 Eng ko'p keshbeklar egalari"),
        ]
    ],
    resize_keyboard=True
)

channel_group = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="Kanal qo'shish"),
            KeyboardButton(text="Kanal o'chirish"),
        ],
        [
            KeyboardButton(text="Guruh qo'shish"),
            KeyboardButton(text="Guruh o'chirish"),
        ],
    ],
    resize_keyboard=True
)

admin_seller = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="Admin qo'shish"),
            KeyboardButton(text="Admin o'chirish"),
        ],
        [
            KeyboardButton(text="Sotuvchi qo'shish"),
            KeyboardButton(text="Sotuvchi o'chirish"),
        ],
    ],
    resize_keyboard=True
)

branchs = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="Filial qo'shish"),
            KeyboardButton(text="Filial o'chirish"),
        ]
    ],
    resize_keyboard=True
)
