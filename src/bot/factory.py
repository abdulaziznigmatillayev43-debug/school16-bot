from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.storage.redis import RedisStorage
from aiogram.types import BotCommand, BotCommandScopeChat, BotCommandScopeDefault
from redis.asyncio import Redis

from src.config import settings
from src.database.session import SessionLocal
from src.handlers import (
    admin_auth,
    admin_commands,
    admin_content,
    admin_core,
    admin_excel,
    admin_school,
    ai,
    attendance,
    cabinet,
    certificates,
    classes,
    events,
    grades,
    homework,
    language,
    library,
    messages,
    news,
    olympiad,
    polls,
    profile,
    quiz,
    rating,
    schedule,
    start,
    tickets,
)
from src.middlewares.db import DbSessionMiddleware
from src.middlewares.throttling import ThrottlingMiddleware


def create_bot() -> Bot:
    return Bot(token=settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))


def build_dispatcher(redis: Redis | None) -> Dispatcher:
    dp = Dispatcher(storage=RedisStorage(redis) if redis else MemoryStorage())
    dp.update.outer_middleware(ThrottlingMiddleware(redis, limit=settings.throttle_limit))
    db_mw = DbSessionMiddleware(SessionLocal)
    dp.message.outer_middleware(db_mw)
    dp.callback_query.outer_middleware(db_mw)
    # Tartib muhim: start (/cancel) birinchi bo'lsin
    dp.include_routers(
        start.router, language.router, profile.router, schedule.router, homework.router, grades.router,
        attendance.router, rating.router, classes.router, news.router, events.router, library.router,
        olympiad.router, polls.router, quiz.router, messages.router, cabinet.router, certificates.router, ai.router, tickets.router,
        admin_core.router, admin_school.router, admin_content.router, admin_excel.router, admin_commands.router, admin_auth.router,  # admin_auth oxirida
    )
    return dp


USER_COMMANDS = [BotCommand(command="start", description="Bosh menyu"), BotCommand(command="cancel", description="Bekor qilish")]
ADMIN_COMMANDS = USER_COMMANDS + [
    BotCommand(command="admin", description="Admin panel"),
    BotCommand(command="help_admin", description="Admin buyruqlari yordami"),
    BotCommand(command="yangilik", description="Yangilik yaratib yuborish"),
    BotCommand(command="rejalash", description="Yangilikni vaqtga rejalash"),
    BotCommand(command="xabar", description="Hammaga/sinfga xabar"),
    BotCommand(command="jadval", description="Dars jadvalini ko'rish/o'zgartirish"),
    BotCommand(command="stat", description="Qisqa statistika"),
    BotCommand(command="2fa", description="2FA sozlash"),
]


async def setup_commands(bot: Bot) -> None:
    """Telegram'dagi «/» menyusini sozlaydi (admin uchun kengaytirilgan)."""
    try:
        await bot.set_my_commands(USER_COMMANDS, scope=BotCommandScopeDefault())
        for admin_id in settings.admin_ids:
            await bot.set_my_commands(ADMIN_COMMANDS, scope=BotCommandScopeChat(chat_id=admin_id))
    except Exception:  # menyu sozlanmasa ham bot ishlayveradi
        pass
