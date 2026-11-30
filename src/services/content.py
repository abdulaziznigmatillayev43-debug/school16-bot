import secrets

from sqlalchemy.ext.asyncio import AsyncSession

from src.models import Announcement, AuditLog, Ticket, User
from src.repositories.repos import AnnouncementRepository, AuditRepository, TicketRepository


class TicketService:
    def __init__(self, session: AsyncSession) -> None:
        self.repo = TicketRepository(session)

    async def create(self, user: User, kind: str, text: str) -> Ticket:
        while True:
            tracking_id = f"T-{secrets.token_hex(3).upper()}"
            if await self.repo.by_tracking_id(tracking_id) is None:
                break
        return await self.repo.add(Ticket(tracking_id=tracking_id, user_id=user.id, kind=kind, text=text))

    async def find_for_user(self, user: User, tracking_id: str) -> Ticket | None:
        ticket = await self.repo.by_tracking_id(tracking_id.strip().upper())
        # Foydalanuvchi faqat o'z murojaatini ko'ra oladi
        return ticket if ticket and ticket.user_id == user.id else None


class AnnouncementService:
    def __init__(self, session: AsyncSession) -> None:
        self.repo = AnnouncementRepository(session)
        self.audit = AuditRepository(session)

    async def create(self, author: User, title: str, body: str) -> Announcement:
        item = await self.repo.add(Announcement(title=title, body=body, author_id=author.id))
        await self.audit.add(
            AuditLog(actor_telegram_id=author.telegram_id, action="news.create", details=title)
        )
        return item
