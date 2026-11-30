from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject
from sqlalchemy.ext.asyncio import async_sessionmaker

from src.repositories.repos import UserRepository
from src.services.user import UserService
from src.utils.common import aware, utcnow
from src.utils.i18n import make_translator


class DbSessionMiddleware(BaseMiddleware):
    """Har bir update uchun session ochadi, foydalanuvchini topadi/yaratadi va tarjimonni beradi."""

    def __init__(self, sessionmaker: async_sessionmaker) -> None:
        self.sessionmaker = sessionmaker

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        async with self.sessionmaker() as session:
            data["session"] = session
            tg_user = data.get("event_from_user")
            if tg_user is not None and not tg_user.is_bot:
                user = await UserService(UserRepository(session)).get_or_register(tg_user)
                if not user.is_active:
                    return None
                now = utcnow()
                if user.last_seen_at is None or now - aware(user.last_seen_at) > timedelta(minutes=1):
                    user.last_seen_at = now
                data["user"] = user
                data["t"] = make_translator(user.language)
            result = await handler(event, data)
            await session.commit()
            return result
