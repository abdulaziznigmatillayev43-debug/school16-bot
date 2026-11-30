from html import escape

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.handlers.common import class_chooser, pick_student, require_staff
from src.models import Grade, Subject, User
from src.services.school import avg_grade, get_subjects, parents_of, students_of
from src.utils.common import arg, b, back_row, grid, kb, notify
from src.utils.i18n import Translator
from src.utils.ui import show

router = Router(name="grades")


@router.callback_query(F.data.regexp(r"^gr:my(:\d+)?$"))
async def my_grades(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    parts = (cb.data or "").split(":")
    student = await pick_student(cb, session, user, t, "gr:my", int(parts[2]) if len(parts) > 2 else None)
    if student is None:
        return
    q = (
        select(Grade.value, Subject.name)
        .join(Subject, Subject.id == Grade.subject_id)
        .where(Grade.student_id == student.id)
        .order_by(Grade.id.desc())
        .limit(80)
    )
    by_subject: dict[str, list[int]] = {}
    for value, name in (await session.execute(q)).all():
        by_subject.setdefault(name, []).append(value)
    head = f"📊 <b>Baholar</b> · {escape(student.full_name)}\n\n"
    if not by_subject:
        body = "<i>Hozircha baho qo'yilmagan.</i>"
    else:
        lines = [
            f"📘 <b>{escape(n)}</b>: {', '.join(map(str, v[:8]))} → o'rtacha <b>{sum(v) / len(v):.2f}</b>"
            for n, v in by_subject.items()
        ]
        overall = await avg_grade(session, student.id)
        body = "\n".join(lines) + f"\n\n📈 Umumiy o'rtacha: <b>{overall:.2f}</b>"
    await show(cb, head + body, kb([back_row(t)]))


@router.callback_query(F.data == "gr:new")
async def new(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    if await require_staff(cb, user, t):
        await class_chooser(cb, session, t, "gr:cls", "🏫 <b>Qaysi sinf?</b>")


@router.callback_query(F.data.regexp(r"^gr:cls:\d+$"))
async def pick_student_(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    if not await require_staff(cb, user, t):
        return
    students = await students_of(session, arg(cb.data, 2))
    if not students:
        await show(cb, "👨‍🎓 Bu sinfda o'quvchilar yo'q.", kb([back_row(t)]))
        return
    rows = grid([b(s.full_name[:24], f"gr:st:{s.id}") for s in students[:40]], 2)
    rows.append(back_row(t))
    await show(cb, "👨‍🎓 <b>O'quvchini tanlang</b>", kb(rows))


@router.callback_query(F.data.regexp(r"^gr:st:\d+$"))
async def pick_subject(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    if not await require_staff(cb, user, t):
        return
    subjects = await get_subjects(session)
    if not subjects:
        await show(cb, "📘 Hali fanlar qo'shilmagan (administrator qo'shadi).", kb([back_row(t)]))
        return
    sid = arg(cb.data, 2)
    rows = grid([b(s.name, f"gr:sub:{sid}:{s.id}") for s in subjects], 2)
    rows.append(back_row(t))
    await show(cb, "📘 <b>Fanni tanlang</b>", kb(rows))


@router.callback_query(F.data.regexp(r"^gr:sub:\d+:\d+$"))
async def pick_value(cb: CallbackQuery, user: User, t: Translator) -> None:
    if not await require_staff(cb, user, t):
        return
    sid, sub = arg(cb.data, 2), arg(cb.data, 3)
    row = [b(str(v), f"gr:val:{sid}:{sub}:{v}") for v in (2, 3, 4, 5)]
    await show(cb, "✅ <b>Bahoni tanlang</b>", kb([row, back_row(t)]))


@router.callback_query(F.data.regexp(r"^gr:val:\d+:\d+:[2-5]$"))
async def save(cb: CallbackQuery, session: AsyncSession, user: User, bot: Bot, t: Translator) -> None:
    if not await require_staff(cb, user, t):
        return
    sid, sub, val = arg(cb.data, 2), arg(cb.data, 3), arg(cb.data, 4)
    student, subject = await session.get(User, sid), await session.get(Subject, sub)
    if student is None or subject is None:
        await cb.answer("❌ Topilmadi", show_alert=True)
        return
    session.add(Grade(student_id=sid, subject_id=sub, teacher_id=user.id, value=val))
    await notify(bot, session, [student, *await parents_of(session, sid)],
                 f"📊 {student.full_name}: {subject.name} fanidan baho — {val}")
    await show(cb, f"✅ Baho qo'yildi: <b>{escape(student.full_name)}</b> · {escape(subject.name)} · <b>{val}</b>",
               kb([[b("➕ Yana baho", "gr:new")], back_row(t)]))
