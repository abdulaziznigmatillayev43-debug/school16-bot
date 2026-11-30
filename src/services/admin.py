from sqlalchemy.ext.asyncio import AsyncSession

from src.models import AuditLog, Role, Ticket, TicketStatus, User
from src.repositories.repos import (
    AnnouncementRepository,
    AuditRepository,
    TicketRepository,
    UserRepository,
)


class AdminService:
    def __init__(self, session: AsyncSession) -> None:
        self.users = UserRepository(session)
        self.tickets = TicketRepository(session)
        self.news = AnnouncementRepository(session)
        self.audit = AuditRepository(session)

    async def stats(self) -> dict:
        return {
            "users": await self.users.count(),
            "by_role": await self.users.count_by_role(),
            "open_tickets": await self.tickets.count_open(),
            "announcements": await self.news.count(),
        }

    async def verify_teacher(self, admin_tid: int, teacher_tid: int) -> User | None:
        user = await self.users.get_by_telegram_id(teacher_tid)
        if user is None or user.role != Role.TEACHER.value:
            return None
        user.is_verified = True
        await self.audit.add(
            AuditLog(actor_telegram_id=admin_tid, action="teacher.verify", details=str(teacher_tid))
        )
        return user

    async def close_ticket(self, admin_tid: int, ticket_id: int) -> Ticket | None:
        ticket = await self.tickets.get(ticket_id)
        if ticket is None:
            return None
        ticket.status = TicketStatus.CLOSED.value
        await self.audit.add(
            AuditLog(actor_telegram_id=admin_tid, action="ticket.close", details=ticket.tracking_id)
        )
        return ticket
