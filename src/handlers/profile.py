import secrets
from html import escape

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models import ParentChild, Role, User
from src.services.school import children_of, class_name, get_classes
from src.states.forms import ParForm
from src.utils.common import ROLE_NAMES, arg, b, back_row, grid, kb
from src.utils.i18n import Translator
from src.utils.ui import show

router = Router(name="profile")


async def _render(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    lines = ["⚙️ <b>Profil</b>\n", f"👤 {escape(user.full_name)}", f"🎭 Rol: {ROLE_NAMES.get(user.role, '-')}"]
    rows = []
    if user.role == Role.STUDENT.value:
        if not user.link_code:
            user.link_code = secrets.token_hex(3).upper()
        lines.append(f"🏫 Sinf: <b>{escape(await class_name(session, user.class_id))}</b>")
        lines.append(f"🔑 Ulanish kodi: <code>{user.link_code}</code>\n<i>Ota-onangiz shu kod bilan sizni ulaydi.</i>")
        rows.append([b("🏫 Sinfni tanlash", "profile:class")])
    if user.role == Role.PARENT.value:
        kids = await children_of(session, user.id)
        lines.append("👨‍👩‍👧 Farzandlar: " + (", ".join(escape(k.full_name) for k in kids) or "ulanmagan"))
        rows.append([b("➕ Farzandni ulash", "profile:link")])
        rows += [[b(f"❌ {k.full_name} ni uzish", f"profile:unlink:{k.id}")] for k in kids]
    rows.append([b("🌍 Tilni o'zgartirish", "lang:menu")])
    rows.append(back_row(t))
    await show(cb, "\n".join(lines), kb(rows))


@router.callback_query(F.data == "profile:menu")
async def menu(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, t: Translator) -> None:
    await state.clear()
    await _render(cb, session, user, t)


@router.callback_query(F.data == "profile:class")
async def choose_class(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    if user.role != Role.STUDENT.value:
        await cb.answer(t("no_access"), show_alert=True)
        return
    classes = await get_classes(session)
    if not classes:
        await show(cb, "🏫 Hali sinflar qo'shilmagan. Administratorga murojaat qiling.", kb([back_row(t, "profile:menu")]))
        return
    rows = grid([b(c.name, f"profile:setclass:{c.id}") for c in classes], 3)
    rows.append(back_row(t, "profile:menu"))
    await show(cb, "🏫 <b>Sinfingizni tanlang</b>", kb(rows))


@router.callback_query(F.data.regexp(r"^profile:setclass:\d+$"))
async def set_class(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    if user.role == Role.STUDENT.value:
        user.class_id = arg(cb.data, 2)
    await _render(cb, session, user, t)


@router.callback_query(F.data == "profile:link")
async def link_start(cb: CallbackQuery, state: FSMContext, user: User, t: Translator) -> None:
    if user.role != Role.PARENT.value:
        await cb.answer(t("no_access"), show_alert=True)
        return
    await state.set_state(ParForm.code)
    await show(cb, "🔑 Farzandingizning <b>ulanish kodini</b> yuboring.\n(Kod uning Profil bo'limida. Bekor qilish: /cancel)")


@router.message(StateFilter(ParForm.code), F.text)
async def link_code(message: Message, state: FSMContext, session: AsyncSession, user: User, t: Translator) -> None:
    code = (message.text or "").strip().upper()
    student = await session.scalar(select(User).where(User.link_code == code, User.role == Role.STUDENT.value))
    await state.clear()
    if student is None:
        await message.answer("❌ Bunday kod topilmadi.", reply_markup=kb([back_row(t, "profile:menu")]))
        return
    exists = await session.scalar(
        select(ParentChild).where(ParentChild.parent_id == user.id, ParentChild.student_id == student.id)
    )
    if not exists:
        session.add(ParentChild(parent_id=user.id, student_id=student.id))
    await message.answer(
        f"✅ <b>{escape(student.full_name)}</b> farzandingiz sifatida ulandi.", reply_markup=kb([back_row(t, "profile:menu")])
    )


@router.callback_query(F.data.regexp(r"^profile:unlink:\d+$"))
async def unlink(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    await session.execute(delete(ParentChild).where(ParentChild.parent_id == user.id, ParentChild.student_id == arg(cb.data, 2)))
    await _render(cb, session, user, t)
