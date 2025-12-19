from aiogram import Router
from aiogram.types import Message
from aiogram.filters import CommandStart


router: Router = Router()

@router.message(CommandStart())
async def cmd_start(message: Message):
    await message.answer(
        f"Assalomu alaykum, <i>{message.from_user.full_name}</i> !\n"
    )