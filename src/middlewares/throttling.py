import time
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject
from redis.asyncio import Redis


class ThrottlingMiddleware(BaseMiddleware):
    """Anti-spam: window soniya ichida limit tadan ko'p update'ni o'tkazmaydi.
    Redis bo'lmasa xotirada ishlaydi (lokal rejim)."""

    def __init__(self, redis: Redis | None, limit: int = 15, window: int = 10) -> None:
        self.redis, self.limit, self.window = redis, limit, window
        self._local: dict[int, tuple[float, int]] = {}

    async def _hit(self, user_id: int) -> int:
        if self.redis is not None:
            key = f"throttle:{user_id}"
            count = await self.redis.incr(key)
            if count == 1:
                await self.redis.expire(key, self.window)
            return count
        now = time.monotonic()
        start, count = self._local.get(user_id, (now, 0))
        if now - start > self.window:
            start, count = now, 0
        self._local[user_id] = (start, count + 1)
        return count + 1

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user = data.get("event_from_user")
        if tg_user is not None and await self._hit(tg_user.id) > self.limit:
            return None
        return await handler(event, data)
