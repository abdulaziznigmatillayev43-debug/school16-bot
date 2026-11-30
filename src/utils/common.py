import asyncio
import logging
from datetime import UTC, date, datetime, timedelta
from html import escape
from zoneinfo import ZoneInfo

from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.models import Notification, Role, User
from src.utils.i18n import Translator

log = logging.getLogger(__name__)
TZ = ZoneInfo("Asia/Tashkent")
WEEKDAYS = ["Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba", "Yakshanba"]
WEEKDAYS_SHORT = ["Du", "Se", "Ch", "Pa", "Ju", "Sh"]
ROLE_NAMES = {"student": "O'quvchi", "teacher": "O'qituvchi", "parent": "Ota-ona", "admin": "Administrator", "none": "-"}


def today() -> date:
    return datetime.now(TZ).date()


def utcnow() -> datetime:
    return datetime.now(UTC)


def aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def b(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def kb(rows: list[list[InlineKeyboardButton]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=rows)


def grid(buttons: list[InlineKeyboardButton], size: int = 2) -> list[list[InlineKeyboardButton]]:
    return [buttons[i : i + size] for i in range(0, len(buttons), size)]


def back_row(t: Translator, target: str = "nav:panel") -> list[InlineKeyboardButton]:
    return [b(t("back"), target)]


def is_admin_id(user: User) -> bool:
    return user.telegram_id in settings.admin_ids


def is_staff(user: User) -> bool:
    return is_admin_id(user) or (user.role == Role.TEACHER.value and user.is_verified)


def parse_date(text: str) -> date | None:
    """'-' -> None, 'DD.MM.YYYY' -> date, aks holda ValueError."""
    text = text.strip()
    if text in {"-", ""}:
        return None
    return datetime.strptime(text, "%d.%m.%Y").date()


def fmt_date(d: date | None) -> str:
    return d.strftime("%d.%m.%Y") if d else "-"


def arg(data: str | None, idx: int) -> int:
    return int((data or "").split(":")[idx])


async def notify(bot: Bot, session: AsyncSession, users: list[User], text: str) -> None:
    """Bildirishnomani bazaga yozadi va Telegram orqali yuboradi."""
    for u in users:
        session.add(Notification(user_id=u.id, text=text[:500]))
        try:
            await bot.send_message(u.telegram_id, f"🔔 {escape(text)}")
        except Exception:  # bot bloklangan bo'lishi mumkin
            log.debug("notify failed for %s", u.telegram_id)
        await asyncio.sleep(0.035)  # Telegram limiti (~30 xabar/soniya)


def parse_local_dt(text: str) -> datetime:
    """'DD.MM.YYYY HH:MM' (Toshkent vaqti) -> UTC datetime. Xato bo'lsa ValueError."""
    return datetime.strptime(text.strip(), "%d.%m.%Y %H:%M").replace(tzinfo=TZ).astimezone(UTC)


def fmt_local(dt: datetime) -> str:
    return aware(dt).astimezone(TZ).strftime("%d.%m.%Y %H:%M")


def next_date_for_weekday(wd: int) -> date:
    """Bugun yoki undan keyingi eng yaqin hafta kuni (0=Dushanba)."""
    t = today()
    return t + timedelta(days=(wd - t.weekday()) % 7)
