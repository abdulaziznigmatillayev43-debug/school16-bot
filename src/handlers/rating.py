from html import escape

from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.handlers.common import class_chooser, pick_student, require_staff
from src.models import Achievement, User
from src.services.school import badge, get_classes, leaderboard, parents_of, points, students_of
from src.states.forms import RateForm
from src.utils.common import arg, b, back_row, grid, is_staff, kb, notify
from src.utils.i18n import Translator
from src.utils.ui import show

router = Router(name="rating")


@router.callback_query(F.data == "rate:top")
async def top(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    board = await leaderboard(session, 10)
    classes = {c.id: c.name for c in await get_classes(session)}
    medals = ["🥇", "🥈", "🥉"]
    lines = [
        f"{medals[i] if i < 3 else f'{i + 1}.'} {escape(u.full_name)} ({classes.get(u.class_id, '-')}) — <b>{p}</b> ball · {badge(p)}"
        for i, (u, p) in enumerate(board)
    ]
    text = "🏆 <b>Reyting</b>\n\n" + ("\n".join(lines) if lines else "<i>Hozircha ball berilmagan.</i>")
    if user.role == "student":
        text += f"\n\n⭐ Sizning ballingiz: <b>{await points(session, user.id)}</b>"
    rows = []
    if is_staff(user):
        rows.append([b("➕ Rag'bat berish", "rate:award")])
    rows.append(back_row(t))
    await show(cb, text, kb(rows))


@router.callback_query(F.data.regexp(r"^rate:my(:\d+)?$"))
async def my(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    parts = (cb.data or "").split(":")
    student = await pick_student(cb, session, user, t, "rate:my", int(parts[2]) if len(parts) > 2 else None)
    if student is None:
        return
    items = (await session.scalars(
        select(Achievement).where(Achievement.user_id == student.id).order_by(Achievement.id.desc()).limit(10)
    )).all()
    total = await points(session, student.id)
    lines = [f"• {escape(a.title)} (+{a.points}) · {a.created_at:%d.%m}" for a in items]
    text = (
        f"🎓 <b>Yutuqlar</b> · {escape(student.full_name)}\n\n⭐ Jami: <b>{total}</b> ball · {badge(total)}\n\n"
        + ("\n".join(lines) if lines else "<i>Hozircha yutuq yo'q.</i>")
    )
    await show(cb, text, kb([back_row(t)]))


@router.callback_query(F.data == "rate:award")
async def award(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    if await require_staff(cb, user, t):
        await class_chooser(cb, session, t, "rate:cls", "🏫 <b>Qaysi sinf o'quvchisi?</b>")


@router.callback_query(F.data.regexp(r"^rate:cls:\d+$"))
async def pick(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    if not await require_staff(cb, user, t):
        return
    students = await students_of(session, arg(cb.data, 2))
    if not students:
        await show(cb, "👨‍🎓 Bu sinfda o'quvchilar yo'q.", kb([back_row(t)]))
        return
    rows = grid([b(s.full_name[:24], f"rate:st:{s.id}") for s in students[:40]], 2)
    rows.append(back_row(t))
    await show(cb, "👨‍🎓 <b>O'quvchini tanlang</b>", kb(rows))


@router.callback_query(F.data.regexp(r"^rate:st:\d+$"))
async def pick_points(cb: CallbackQuery, user: User, t: Translator) -> None:
    if not await require_staff(cb, user, t):
        return
    sid = arg(cb.data, 2)
    row = [b(f"+{p}", f"rate:pts:{sid}:{p}") for p in (1, 2, 3, 5, 10)]
    await show(cb, "⭐ <b>Necha ball beriladi?</b>", kb([row, back_row(t)]))


@router.callback_query(F.data.regexp(r"^rate:pts:\d+:\d+$"))
async def ask_reason(cb: CallbackQuery, state: FSMContext, user: User, t: Translator) -> None:
    if not await require_staff(cb, user, t):
        return
    await state.set_state(RateForm.reason)
    await state.update_data(sid=arg(cb.data, 2), pts=arg(cb.data, 3))
    await show(cb, "✍️ Sababini yozing (masalan: Darsda faol qatnashdi).\n(Bekor qilish: /cancel)")


@router.message(StateFilter(RateForm.reason), F.text)
async def save(message: Message, state: FSMContext, session: AsyncSession, user: User, bot: Bot, t: Translator) -> None:
    data = await state.get_data()
    await state.clear()
    student = await session.get(User, data["sid"])
    if student is None:
        await message.answer("❌ O'quvchi topilmadi.")
        return
    reason = (message.text or "").strip()[:150]
    session.add(Achievement(user_id=student.id, title=reason, points=data["pts"], awarded_by=user.id))
    await notify(bot, session, [student, *await parents_of(session, student.id)],
                 f"🎓 {student.full_name}: +{data['pts']} ball — {reason}")
    await message.answer("✅ Rag'bat berildi.", reply_markup=kb([[b("➕ Yana", "rate:award")], back_row(t)]))
