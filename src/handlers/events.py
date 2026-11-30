from html import escape

from aiogram import F, Router
from aiogram.types import CallbackQuery
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models import Event, User
from src.utils.common import b, back_row, fmt_date, is_admin_id, kb, today
from src.utils.i18n import Translator
from src.utils.ui import show

router = Router(name="events")
TITLES = {"event": "📅 Tadbirlar", "meeting": "📅 Yig'ilishlar"}


async def events_screen(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator, kind: str) -> None:
    q = (
        select(Event)
        .where(Event.kind == kind, or_(Event.event_date.is_(None), Event.event_date >= today()))
        .order_by(Event.event_date.is_(None), Event.event_date, Event.id.desc())
        .limit(10)
    )
    items = (await session.scalars(q)).all()
    lines = [
        f"🗓 <b>{escape(e.title)}</b> · {fmt_date(e.event_date)}\n{escape(e.body)}" for e in items
    ]
    text = f"<b>{TITLES.get(kind, kind)}</b>\n\n" + ("\n\n".join(lines) if lines else "<i>Hozircha rejalashtirilgan yo'q.</i>")
    rows = []
    if is_admin_id(user):
        rows += [[b(f"🗑 {e.title[:30]}", f"admin:ev_del:{e.id}:{kind}")] for e in items]
        rows.append([b("➕ Qo'shish", f"admin:ev_new:{kind}")])
    rows.append(back_row(t))
    await show(cb, text, kb(rows))


@router.callback_query(F.data.regexp(r"^ev:list:(event|meeting)$"))
async def list_events(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    await events_screen(cb, session, user, t, (cb.data or "").split(":")[2])
