from html import escape

from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.handlers.common import class_chooser, need_class, pick_student, require_staff
from src.models import Homework, Subject, User
from src.services.school import audience, class_name, get_subjects
from src.states.forms import HwForm
from src.utils.common import arg, b, back_row, fmt_date, grid, kb, notify, parse_date
from src.utils.i18n import Translator
from src.utils.ui import show

router = Router(name="homework")


@router.callback_query(F.data.regexp(r"^hw:view(:\d+)?$"))
async def view(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    parts = (cb.data or "").split(":")
    student = await pick_student(cb, session, user, t, "hw:view", int(parts[2]) if len(parts) > 2 else None)
    if student is None or not await need_class(cb, t, student, student.id == user.id):
        return
    q = (
        select(Homework, Subject.name)
        .join(Subject, Subject.id == Homework.subject_id)
        .where(Homework.class_id == student.class_id)
        .order_by(Homework.id.desc())
        .limit(10)
    )
    rows = (await session.execute(q)).all()
    head = f"📝 <b>Uy vazifalari</b> · {escape(await class_name(session, student.class_id))}\n"
    if not rows:
        body = "\n<i>Hozircha vazifa yo'q.</i>"
    else:
        body = "\n" + "\n\n".join(
            f"📘 <b>{escape(name)}</b> · {hw.created_at:%d.%m}\n{escape(hw.text)}"
            + (f"\n⏰ Muddat: {fmt_date(hw.due_date)}" if hw.due_date else "")
            for hw, name in rows
        )
    await show(cb, head + body, kb([back_row(t)]))


@router.callback_query(F.data == "hw:new")
async def new(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    if await require_staff(cb, user, t):
        await class_chooser(cb, session, t, "hw:cls", "🏫 <b>Qaysi sinfga vazifa beriladi?</b>")


@router.callback_query(F.data.regexp(r"^hw:cls:\d+$"))
async def pick_subject(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    if not await require_staff(cb, user, t):
        return
    subjects = await get_subjects(session)
    if not subjects:
        await show(cb, "📘 Hali fanlar qo'shilmagan. Administrator fanlarni qo'shishi kerak.", kb([back_row(t)]))
        return
    cid = arg(cb.data, 2)
    rows = grid([b(s.name, f"hw:sub:{cid}:{s.id}") for s in subjects], 2)
    rows.append(back_row(t))
    await show(cb, "📘 <b>Fanni tanlang</b>", kb(rows))


@router.callback_query(F.data.regexp(r"^hw:sub:\d+:\d+$"))
async def ask_text(cb: CallbackQuery, state: FSMContext, user: User, t: Translator) -> None:
    if not await require_staff(cb, user, t):
        return
    await state.set_state(HwForm.text)
    await state.update_data(cid=arg(cb.data, 2), sid=arg(cb.data, 3))
    await show(cb, "✍️ Uy vazifasi matnini yuboring (maks. 1000 belgi).\n(Bekor qilish: /cancel)")


@router.message(StateFilter(HwForm.text), F.text)
async def got_text(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip()
    if len(text) > 1000:
        await message.answer("⚠️ Matn 1000 belgidan oshmasin.")
        return
    await state.update_data(text=text)
    await state.set_state(HwForm.due)
    await message.answer("⏰ Topshirish muddati: <code>DD.MM.YYYY</code> (masalan 05.12.2026) yoki <code>-</code>")


@router.message(StateFilter(HwForm.due), F.text)
async def got_due(
    message: Message, state: FSMContext, session: AsyncSession, user: User, bot: Bot, t: Translator
) -> None:
    try:
        due = parse_date(message.text or "")
    except ValueError:
        await message.answer("⚠️ Sana formati noto'g'ri. Masalan: 05.12.2026 yoki -")
        return
    data = await state.get_data()
    await state.clear()
    session.add(
        Homework(class_id=data["cid"], subject_id=data["sid"], teacher_id=user.id, text=data["text"], due_date=due)
    )
    subject = await session.get(Subject, data["sid"])
    cname = await class_name(session, data["cid"])
    await notify(
        bot, session, await audience(session, data["cid"]),
        f"📝 Yangi uy vazifasi ({cname}): {subject.name if subject else ''}",
    )
    await message.answer("✅ Uy vazifasi joylandi va sinfga xabar yuborildi.", reply_markup=kb([back_row(t)]))
