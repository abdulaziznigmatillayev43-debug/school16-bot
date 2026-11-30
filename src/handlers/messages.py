from html import escape

from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.models import Notification, Role, User
from src.states.forms import MsgForm
from src.utils.common import ROLE_NAMES, arg, b, back_row, grid, kb
from src.utils.i18n import Translator
from src.utils.ui import show

router = Router(name="messages")


@router.callback_query(F.data == "msg:teachers")
async def teachers(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    items = (await session.scalars(
        select(User).where(User.role == Role.TEACHER.value, User.is_verified.is_(True), User.is_active.is_(True))
        .order_by(User.full_name).limit(30)
    )).all()
    if not items:
        await show(cb, "👩‍🏫 Hozircha tasdiqlangan o'qituvchilar yo'q.", kb([back_row(t)]))
        return
    rows = grid([b(u.full_name[:24], f"msg:to:{u.telegram_id}") for u in items], 2)
    rows.append(back_row(t))
    await show(cb, "💬 <b>Qaysi o'qituvchiga yozasiz?</b>", kb(rows))


@router.callback_query(F.data.regexp(r"^msg:(to|reply):\d+$"))
async def start(cb: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    target = arg(cb.data, 2)
    user = await session.scalar(select(User).where(User.telegram_id == target, User.is_active.is_(True)))
    if user is None:
        await cb.answer("❌ Foydalanuvchi topilmadi", show_alert=True)
        return
    await state.set_state(MsgForm.text)
    await state.update_data(to=target)
    await show(cb, f"✍️ <b>{escape(user.full_name)}</b> ga xabaringizni yozing.\n(Bekor qilish: /cancel)")


@router.message(StateFilter(MsgForm.text), F.text)
async def send(message: Message, state: FSMContext, user: User, bot: Bot, t: Translator) -> None:
    data = await state.get_data()
    await state.clear()
    text = (message.text or "").strip()[:1500]
    try:
        await bot.send_message(
            data["to"],
            f"💬 <b>{escape(user.full_name)}</b> ({ROLE_NAMES.get(user.role, '-')}) yozdi:\n\n{escape(text)}",
            reply_markup=kb([[b("↩️ Javob berish", f"msg:reply:{user.telegram_id}")]]),
        )
        await message.answer("✅ Xabar yuborildi.", reply_markup=kb([back_row(t)]))
    except Exception:
        await message.answer("❌ Xabarni yetkazib bo'lmadi (foydalanuvchi botni bloklagan bo'lishi mumkin).")


@router.callback_query(F.data == "nt:list")
async def notifications(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    items = (await session.scalars(
        select(Notification).where(Notification.user_id == user.id).order_by(Notification.id.desc()).limit(15)
    )).all()
    lines = [("🆕 " if not n.is_read else "• ") + f"{escape(n.text)} <i>({n.created_at:%d.%m %H:%M})</i>" for n in items]
    text = "🔔 <b>Bildirishnomalar</b>\n\n" + ("\n\n".join(lines) if lines else "<i>Hozircha yo'q.</i>")
    await session.execute(update(Notification).where(Notification.user_id == user.id, Notification.is_read.is_(False)).values(is_read=True))
    await show(cb, text, kb([back_row(t)]))
