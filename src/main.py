import asyncio
import logging

import uvicorn
from redis.asyncio import Redis

from src.bot.factory import build_dispatcher, create_bot, setup_commands
from src.config import settings
from src.scheduler.jobs import build_scheduler
from src.utils.logging import setup_logging

log = logging.getLogger(__name__)


async def run_polling() -> None:
    redis = Redis.from_url(settings.redis_url) if settings.redis_url else None
    bot = create_bot()
    dp = build_dispatcher(redis)
    scheduler = build_scheduler(bot)
    scheduler.start()
    await bot.delete_webhook(drop_pending_updates=True)
    await setup_commands(bot)
    log.info("Bot polling rejimida ishga tushdi")
    try:
        await dp.start_polling(bot)
    finally:
        scheduler.shutdown(wait=False)
        await bot.session.close()
        if redis:
            await redis.aclose()


def main() -> None:
    setup_logging()
    if settings.use_webhook:
        uvicorn.run("src.api.main:app", host="0.0.0.0", port=8000)  # noqa: S104
    else:
        asyncio.run(run_polling())


if __name__ == "__main__":
    main()
