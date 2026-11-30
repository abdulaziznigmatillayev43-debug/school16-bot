from html import escape

from aiogram import F, Router
from aiogram.types import CallbackQuery
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.handlers.common import class_chooser, need_class, pick_student
from src.models import Role, Schedule, ScheduleChange, User
from src.services.schedule import get_week, week_text
from src.services.school import class_name
from src.utils.common import WEEKDAYS, WEEKDAYS_SHORT, arg, b, back_row, fmt_date, kb, next_date_for_weekday, today
from src.utils.i18n import Translator
from src.utils.ui import show

router = Router(name="schedule")


async def day_screen(cb: CallbackQuery, session: AsyncSession, t: Translator, cid: int, wd: int) -> None:
    row = await session.scalar(select(Schedule).where(Schedule.class_id == cid, Schedule.weekday == wd))
    name = escape(await class_name(session, cid))
    body = escape(row.text) if row else "<i>Jadval kiritilmagan.</i>"
    text = f"📚 <b>Dars jadvali</b> · {name}\n📅 {WEEKDAYS[wd]}\n\n{body}"
    day = next_date_for_weekday(wd)
    change = await session.scalar(select(ScheduleChange).where(ScheduleChange.class_id == cid, ScheduleChange.day == day))
    if change:
        text += f"\n\n⚠️ <b>O'zgarish ({fmt_date(day)}):</b>\n{escape(change.text)}"
    days = [b(("• " if i == wd else "") + WEEKDAYS_SHORT[i], f"sch:d:{cid}:{i}") for i in range(6)]
    await show(cb, text, kb([days, [b("📆 Butun hafta", f"sch:week:{cid}")], back_row(t)]))


@router.callback_query(F.data.regexp(r"^sch:view(:\d+)?$"))
async def view(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    if user.role in (Role.TEACHER.value, Role.ADMIN.value):
        await class_chooser(cb, session, t, "sch:cls", "🏫 <b>Sinfni tanlang</b>")
        return
    parts = (cb.data or "").split(":")
    student = await pick_student(cb, session, user, t, "sch:view", int(parts[2]) if len(parts) > 2 else None)
    if student is None or not await need_class(cb, t, student, student.id == user.id):
        return
    await day_screen(cb, session, t, student.class_id, today().weekday())


@router.callback_query(F.data.regexp(r"^sch:cls:\d+$"))
async def by_class(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    await day_screen(cb, session, t, arg(cb.data, 2), today().weekday())


@router.callback_query(F.data.regexp(r"^sch:d:\d+:\d+$"))
async def by_day(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    await day_screen(cb, session, t, arg(cb.data, 2), arg(cb.data, 3))


@router.callback_query(F.data.regexp(r"^sch:week:\d+$"))
async def week(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    cid = arg(cb.data, 2)
    text = f"📆 <b>Haftalik jadval</b> · {escape(await class_name(session, cid))}\n\n" + week_text(await get_week(session, cid))
    await show(cb, text, kb([[b("⬅️ Kunlik ko'rinish", f"sch:d:{cid}:{min(today().weekday(), 5)}")], back_row(t)]))
