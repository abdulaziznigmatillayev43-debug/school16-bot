import hmac
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from aiogram.types import Update
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.security import create_token, require_admin
from src.bot.factory import build_dispatcher, create_bot, setup_commands
from src.config import settings
from src.database.session import SessionLocal
from src.scheduler.jobs import build_scheduler
from src.services.admin import AdminService
from src.utils.logging import setup_logging


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    setup_logging()
    redis = Redis.from_url(settings.redis_url) if settings.redis_url else None
    bot = create_bot()
    app.state.bot, app.state.dp = bot, build_dispatcher(redis)
    scheduler = build_scheduler(bot)
    scheduler.start()
    await setup_commands(bot)
    if settings.use_webhook:
        await bot.set_webhook(
            f"{settings.webhook_url}/webhook",
            secret_token=settings.webhook_secret,
            drop_pending_updates=True,
        )
        logging.getLogger(__name__).info("Webhook o'rnatildi")
    yield
    scheduler.shutdown(wait=False)
    if settings.use_webhook:
        await bot.delete_webhook()
    await bot.session.close()
    if redis:
        await redis.aclose()


app = FastAPI(title="16-MAKTAB Bot API", version="0.1.0", lifespan=lifespan)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session


class LoginIn(BaseModel):
    password: str


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/webhook", include_in_schema=False)
async def webhook(
    request: Request, x_telegram_bot_api_secret_token: str | None = Header(default=None)
) -> dict[str, bool]:
    if not hmac.compare_digest(x_telegram_bot_api_secret_token or "", settings.webhook_secret):
        raise HTTPException(403, "Forbidden")
    update = Update.model_validate(await request.json(), context={"bot": request.app.state.bot})
    await request.app.state.dp.feed_update(request.app.state.bot, update)
    return {"ok": True}


@app.post("/api/auth/token", tags=["auth"])
async def login(data: LoginIn) -> dict[str, str]:
    if not settings.api_admin_password:
        raise HTTPException(503, "API login o'chirilgan (API_ADMIN_PASSWORD bo'sh)")
    if not hmac.compare_digest(data.password, settings.api_admin_password):
        raise HTTPException(401, "Noto'g'ri parol")
    return {"access_token": create_token("admin"), "token_type": "bearer"}


@app.get("/api/stats", tags=["admin"])
async def stats(_: str = Depends(require_admin), session: AsyncSession = Depends(get_session)) -> dict:
    return await AdminService(session).stats()
