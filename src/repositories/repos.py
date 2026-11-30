from sqlalchemy import func, select

from src.models import Announcement, AuditLog, Role, Ticket, TicketStatus, User
from src.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    model = User

    async def get_by_telegram_id(self, telegram_id: int) -> User | None:
        return await self.session.scalar(select(User).where(User.telegram_id == telegram_id))

    async def count_by_role(self) -> dict[str, int]:
        rows = await self.session.execute(select(User.role, func.count()).group_by(User.role))
        return {role: n for role, n in rows.all()}

    async def unverified_teachers(self, limit: int = 10) -> list[User]:
        q = select(User).where(User.role == Role.TEACHER.value, User.is_verified.is_(False)).limit(limit)
        return list((await self.session.scalars(q)).all())


class AnnouncementRepository(BaseRepository[Announcement]):
    model = Announcement

    async def latest(self, limit: int = 5) -> list[Announcement]:
        q = select(Announcement).order_by(Announcement.created_at.desc()).limit(limit)
        return list((await self.session.scalars(q)).all())


class TicketRepository(BaseRepository[Ticket]):
    model = Ticket

    async def by_tracking_id(self, tracking_id: str) -> Ticket | None:
        return await self.session.scalar(select(Ticket).where(Ticket.tracking_id == tracking_id))

    async def open_tickets(self, limit: int = 10) -> list[Ticket]:
        q = select(Ticket).where(Ticket.status == TicketStatus.OPEN.value).order_by(Ticket.id).limit(limit)
        return list((await self.session.scalars(q)).all())

    async def count_open(self) -> int:
        q = select(func.count()).select_from(Ticket).where(Ticket.status == TicketStatus.OPEN.value)
        return await self.session.scalar(q) or 0


class AuditRepository(BaseRepository[AuditLog]):
    model = AuditLog
