from html import escape

from aiogram import F, Router
from aiogram.types import CallbackQuery
from sqlalchemy import Float, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.handlers.common import class_chooser, pick_student, require_staff
from src.models import Attendance, Grade, ParentChild, User
from src.services.school import attendance_stats, avg_grade, badge, class_name, leaderboard, points, students_of
from src.utils.common import arg, back_row, is_staff, kb
from src.utils.i18n import Translator
from src.utils.ui import show

router = Router(name="classes")


@router.callback_query(F.data == "cls:students")
async def students_menu(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    if await require_staff(cb, user, t):
        await class_chooser(cb, session, t, "cls:s", "🏫 <b>Qaysi sinf?</b>")


@router.callback_query(F.data.regexp(r"^cls:s:\d+$"))
async def students_list(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    if not is_staff(user):
        await cb.answer(t("no_access"), show_alert=True)
        return
    cid = arg(cb.data, 2)
    students = await students_of(session, cid)
    linked = set((await session.scalars(select(ParentChild.student_id))).all())
    lines = [
        f"{i + 1}. {escape(s.full_name)}" + (f" (@{escape(s.username)})" if s.username else "") + (" 👨‍👩‍👧" if s.id in linked else "")
        for i, s in enumerate(students)
    ]
    text = f"👨‍🎓 <b>{escape(await class_name(session, cid))} sinf o'quvchilari</b> ({len(students)})\n\n" + (
        "\n".join(lines) if lines else "<i>O'quvchilar yo'q.</i>"
    ) + "\n\n👨‍👩‍👧 — ota-onasi ulangan"
    await show(cb, text, kb([back_row(t)]))


@router.callback_query(F.data == "cls:stats")
async def stats_menu(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    if await require_staff(cb, user, t):
        await class_chooser(cb, session, t, "cls:t", "🏫 <b>Qaysi sinf statistikasi?</b>")


@router.callback_query(F.data.regexp(r"^cls:t:\d+$"))
async def stats_show(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    if not is_staff(user):
        await cb.answer(t("no_access"), show_alert=True)
        return
    cid = arg(cb.data, 2)
    students = await students_of(session, cid)
    avg = await session.scalar(
        select(func.avg(cast(Grade.value, Float))).join(User, User.id == Grade.student_id).where(User.class_id == cid)
    )
    present = await session.scalar(select(func.count()).select_from(Attendance).where(Attendance.class_id == cid, Attendance.present.is_(True))) or 0
    total = await session.scalar(select(func.count()).select_from(Attendance).where(Attendance.class_id == cid)) or 0
    top3 = await leaderboard(session, 3, cid)
    text = (
        f"📈 <b>{escape(await class_name(session, cid))} sinf statistikasi</b>\n\n"
        f"👨‍🎓 O'quvchilar: <b>{len(students)}</b>\n"
        f"📊 O'rtacha baho: <b>{f'{avg:.2f}' if avg else '—'}</b>\n"
        f"✅ Davomat: <b>{f'{present * 100 / total:.0f}%' if total else '—'}</b>\n\n"
        "🏆 Faol o'quvchilar:\n" + ("\n".join(f"• {escape(u.full_name)} — {p} ball" for u, p in top3) or "<i>Hozircha yo'q</i>")
    )
    await show(cb, text, kb([back_row(t)]))


@router.callback_query(F.data.regexp(r"^st:my(:\d+)?$"))
async def my_stats(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    parts = (cb.data or "").split(":")
    student = await pick_student(cb, session, user, t, "st:my", int(parts[2]) if len(parts) > 2 else None)
    if student is None:
        return
    avg = await avg_grade(session, student.id)
    present, total = await attendance_stats(session, student.id)
    pts = await points(session, student.id)
    text = (
        f"📈 <b>Statistika</b> · {escape(student.full_name)}\n\n"
        f"🏫 Sinf: {escape(await class_name(session, student.class_id))}\n"
        f"📊 O'rtacha baho: <b>{f'{avg:.2f}' if avg else '—'}</b>\n"
        f"✅ Davomat: <b>{f'{present * 100 / total:.0f}%' if total else '—'}</b>\n"
        f"⭐ Ball: <b>{pts}</b> · {badge(pts)}"
    )
    await show(cb, text, kb([back_row(t)]))
