from dataclasses import dataclass
from dotenv import load_dotenv
import os

@dataclass
class DbConfig:
    """Postgres (Botning o'z bazasi) uchun"""
    host: str
    password: str
    user: str
    database: str
    port: int

@dataclass
class FirebirdConfig:
    """GBS (Firebird) bazasi uchun"""
    dsn: str
    user: str
    password: str
    dll_path: str

@dataclass
class TelegramBotConfig:
    token: str

@dataclass
class Config:
    tg_bot: TelegramBotConfig
    db: DbConfig
    fb: FirebirdConfig  # Mana shu qator keshbek ishlashi uchun shart!

def load_config() -> Config:
    load_dotenv()

    return Config(
        tg_bot=TelegramBotConfig(
            token=os.getenv("BOT_TOKEN")
        ),
        db=DbConfig(
            host=os.getenv("DB_HOST", "localhost"),
            password=os.getenv("DB_PASS"),
            user=os.getenv("DB_USER"),
            database=os.getenv("DB_NAME"),
            port=int(os.getenv("DB_PORT", "5432"))
        ),
        fb=FirebirdConfig(
            dsn=os.getenv("FB_DSN"),
            user=os.getenv("FB_USER", "SYSDBA"),
            password=os.getenv("FB_PASS", "masterkey"),
            dll_path=os.getenv("FB_DLL")
        )
    )