import logging

from aiogram import Bot
from aiogram.types import FSInputFile
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import func, select

from src.config import settings
from src.database.session import SessionLocal
from src.handlers.news import start_broadcast
from src.models import Announcement, User
from src.services.backup import make_backup
from src.services.school import audience
from src.utils.common import utcnow

log = logging.getLogger(__name__)


async def log_metrics() -> None:
    async with SessionLocal() as session:
        total = await session.scalar(select(func.count()).select_from(User))
    log.info("metrics: total_users=%s", total)


async def publish_due(bot: Bot) -> int:
    """Vaqti kelgan rejalashtirilgan e'lonlarni yuboradi. Yuborilganlar soni qaytariladi."""
    async with SessionLocal() as session:
        now = utcnow()
        due = (await session.scalars(select(Announcement).where(
            Announcement.publish_at.is_not(None), Announcement.pushed_at.is_(None), Announcement.publish_at <= now
        ))).all()
        for a in due:
            start_broadcast(bot, [u.telegram_id for u in await audience(session, a.class_id)], a)
            a.pushed_at = now
            log.info("rejalashtirilgan e'lon yuborildi: %s", a.title)
        await session.commit()
        return len(due)


async def daily_backup(bot: Bot) -> None:
    path = make_backup()
    if path is None:
        return
    for admin_id in settings.admin_ids:
        try:
            await bot.send_document(admin_id, FSInputFile(path), caption="💾 Kunlik backup")
        except Exception:
            log.warning("backup yuborilmadi: %s", admin_id)


def build_scheduler(bot: Bot) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="Asia/Tashkent")
    scheduler.add_job(log_metrics, "interval", hours=1, id="log_metrics")
    scheduler.add_job(publish_due, "interval", minutes=1, args=[bot], id="publish_due", max_instances=1)
    scheduler.add_job(daily_backup, "cron", hour=3, minute=0, args=[bot], id="daily_backup")
    return scheduler
