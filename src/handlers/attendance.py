from html import escape

from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.handlers.common import class_chooser, pick_student, require_staff
from src.models import Attendance, User
from src.services.school import attendance_stats, class_name, parents_of, students_of
from src.states.forms import AttForm
from src.utils.common import arg, b, back_row, fmt_date, grid, kb, notify, today
from src.utils.i18n import Translator
from src.utils.ui import show

router = Router(name="attendance")


async def _render(cb: CallbackQuery, session: AsyncSession, state: FSMContext, t: Translator) -> None:
    data = await state.get_data()
    students = await students_of(session, data["cid"])
    absent = set(data["absent"])
    rows = grid(
        [b(("❌ " if s.id in absent else "✅ ") + s.full_name[:20], f"att:t:{s.id}") for s in students[:40]], 2
    )
    rows.append([b("💾 Saqlash", "att:save")])
    rows.append(back_row(t))
    text = (
        f"📊 <b>Davomat</b> · {escape(await class_name(session, data['cid']))} · {fmt_date(today())}\n\n"
        f"Kelmaganlarni bosib ❌ qiling, so'ng saqlang.\n✅ keldi: {len(students) - len(absent)} · ❌ yo'q: {len(absent)}"
    )
    await show(cb, text, kb(rows))


@router.callback_query(F.data == "att:start")
async def start(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    if await require_staff(cb, user, t):
        await class_chooser(cb, session, t, "att:cls", "🏫 <b>Qaysi sinf davomati?</b>")


@router.callback_query(F.data.regexp(r"^att:cls:\d+$"))
async def choose(cb: CallbackQuery, session: AsyncSession, state: FSMContext, user: User, t: Translator) -> None:
    if not await require_staff(cb, user, t):
        return
    cid = arg(cb.data, 2)
    if not await students_of(session, cid):
        await show(cb, "👨‍🎓 Bu sinfda o'quvchilar yo'q.", kb([back_row(t)]))
        return
    await state.set_state(AttForm.marking)
    await state.update_data(cid=cid, absent=[])
    await _render(cb, session, state, t)


@router.callback_query(StateFilter(AttForm.marking), F.data.regexp(r"^att:t:\d+$"))
async def toggle(cb: CallbackQuery, session: AsyncSession, state: FSMContext, t: Translator) -> None:
    sid = arg(cb.data, 2)
    data = await state.get_data()
    absent = set(data["absent"])
    absent ^= {sid}
    await state.update_data(absent=list(absent))
    await _render(cb, session, state, t)


@router.callback_query(StateFilter(AttForm.marking), F.data == "att:save")
async def save(cb: CallbackQuery, session: AsyncSession, state: FSMContext, user: User, bot: Bot, t: Translator) -> None:
    if not await require_staff(cb, user, t):
        return
    data = await state.get_data()
    await state.clear()
    day, absent = today(), set(data["absent"])
    students = await students_of(session, data["cid"])
    for s in students:
        rec = await session.scalar(select(Attendance).where(Attendance.student_id == s.id, Attendance.day == day))
        if rec is None:
            session.add(Attendance(student_id=s.id, class_id=data["cid"], day=day, present=s.id not in absent))
        else:
            rec.present = s.id not in absent
        if s.id in absent:
            await notify(bot, session, await parents_of(session, s.id), f"❌ {s.full_name} bugun ({fmt_date(day)}) darsga kelmadi")
    await show(cb, f"✅ Davomat saqlandi. Kelmaganlar: <b>{len(absent)}</b>", kb([back_row(t)]))


@router.callback_query(F.data.regexp(r"^att:view(:\d+)?$"))
async def view(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    parts = (cb.data or "").split(":")
    student = await pick_student(cb, session, user, t, "att:view", int(parts[2]) if len(parts) > 2 else None)
    if student is None:
        return
    present, total = await attendance_stats(session, student.id)
    q = (
        select(Attendance.day)
        .where(Attendance.student_id == student.id, Attendance.present.is_(False))
        .order_by(Attendance.day.desc())
        .limit(10)
    )
    absent_days = [fmt_date(d) for d in (await session.scalars(q)).all()]
    pct = f"{present * 100 / total:.0f}%" if total else "—"
    text = (
        f"📊 <b>Davomat</b> · {escape(student.full_name)}\n\n"
        f"✅ Qatnashgan: {present} / {total} kun ({pct})\n"
        + ("\n❌ Kelmagan kunlar:\n" + "\n".join(f"• {d}" for d in absent_days) if absent_days else "\n🎉 Qoldirilgan kun yo'q")
    )
    await show(cb, text, kb([back_row(t)]))
