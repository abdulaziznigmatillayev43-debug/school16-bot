from aiogram.filters import BaseFilter
from aiogram.types import CallbackQuery, Message
from aiogram.types import User as TgUser

from src.config import settings
from src.models import User
from src.utils.common import aware, utcnow


def session_valid(user: User) -> bool:
    """2FA yoqilmagan bo'lsa har doim true, yoqilgan bo'lsa kod kiritilgan sessiya amal qilishi kerak."""
    if not user.totp_enabled:
        return True
    return bool(user.admin_session_until and aware(user.admin_session_until) > utcnow())


class IsAdminId(BaseFilter):
    """Telegram ID ADMIN_IDS (.env) ichida bo'lishi shart."""

    async def __call__(self, event: Message | CallbackQuery, event_from_user: TgUser | None = None) -> bool:
        return event_from_user is not None and event_from_user.id in settings.admin_ids


class IsAdmin(BaseFilter):
    """ADMIN_IDS + (2FA yoqilgan bo'lsa) amaldagi admin sessiyasi."""

    async def __call__(
        self, event: Message | CallbackQuery, event_from_user: TgUser | None = None, user: User | None = None
    ) -> bool:
        if event_from_user is None or event_from_user.id not in settings.admin_ids or user is None:
            return False
        return session_valid(user)
