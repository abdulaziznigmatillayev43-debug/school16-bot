from aiogram.types import User as TgUser

from src.models import User
from src.repositories.repos import UserRepository
from src.utils.i18n import LANGS


class UserService:
    def __init__(self, repo: UserRepository) -> None:
        self.repo = repo

    async def get_or_register(self, tg: TgUser) -> User:
        user = await self.repo.get_by_telegram_id(tg.id)
        if user is None:
            lang = tg.language_code if tg.language_code in LANGS else "uz"
            return await self.repo.add(
                User(telegram_id=tg.id, full_name=tg.full_name, username=tg.username, language=lang or "uz")
            )
        if user.full_name != tg.full_name or user.username != tg.username:
            user.full_name, user.username = tg.full_name, tg.username
        return user
