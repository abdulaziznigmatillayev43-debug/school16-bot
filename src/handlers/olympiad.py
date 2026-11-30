from html import escape

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models import Olympiad, OlympiadReg, Role, User
from src.states.forms import OlForm
from src.utils.common import arg, b, back_row, fmt_date, is_admin_id, kb
from src.utils.i18n import Translator
from src.utils.ui import show

router = Router(name="olympiad")


@router.callback_query(F.data == "ol:list")
async def list_(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    items = (await session.scalars(select(Olympiad).order_by(Olympiad.id.desc()).limit(10))).all()
    rows = [[b("🎓 " + o.title[:45], f"ol:v:{o.id}")] for o in items]
    if is_admin_id(user):
        rows.append([b("➕ Olimpiada qo'shish", "admin:ol_new")])
    rows.append(back_row(t))
    await show(cb, "🎓 <b>Olimpiadalar</b>" + ("" if items else "\n\n<i>Hozircha olimpiada yo'q.</i>"), kb(rows))


async def view_screen(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator, oid: int) -> None:
    o = await session.get(Olympiad, oid)
    if o is None:
        await cb.answer("❌ Topilmadi", show_alert=True)
        return
    count = await session.scalar(select(func.count()).select_from(OlympiadReg).where(OlympiadReg.olympiad_id == oid)) or 0
    reg = await session.scalar(select(OlympiadReg).where(OlympiadReg.olympiad_id == oid, OlympiadReg.user_id == user.id))
    text = (
        f"🎓 <b>{escape(o.title)}</b>\n\n{escape(o.description)}\n\n🗓 Sana: {fmt_date(o.event_date)}\n"
        f"👥 Ro'yxatdan o'tganlar: <b>{count}</b>"
    )
    if o.result_text:
        text += f"\n\n🏁 <b>Natijalar:</b>\n{escape(o.result_text)}"
    rows = []
    if user.role == Role.STUDENT.value:
        if reg:
            rows.append([b("❌ Ro'yxatni bekor qilish", f"ol:unreg:{oid}")])
            rows.append([b("📜 Sertifikat yuklash" + (" ✅" if reg.cert_file_id else ""), f"ol:cert:{oid}")])
        else:
            rows.append([b("✅ Ro'yxatdan o'tish", f"ol:reg:{oid}")])
    if is_admin_id(user):
        rows.append([b("🏁 Natija kiritish", f"admin:ol_res:{oid}"), b("👥 Ishtirokchilar", f"admin:ol_regs:{oid}")])
        rows.append([b("🗑 O'chirish", f"admin:ol_del:{oid}")])
    rows.append(back_row(t, "ol:list"))
    await show(cb, text, kb(rows))


@router.callback_query(F.data.regexp(r"^ol:v:\d+$"))
async def view(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    await view_screen(cb, session, user, t, arg(cb.data, 2))


@router.callback_query(F.data.regexp(r"^ol:reg:\d+$"))
async def register(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    oid = arg(cb.data, 2)
    if user.role == Role.STUDENT.value and await session.get(Olympiad, oid):
        exists = await session.scalar(select(OlympiadReg.id).where(OlympiadReg.olympiad_id == oid, OlympiadReg.user_id == user.id))
        if not exists:
            session.add(OlympiadReg(olympiad_id=oid, user_id=user.id))
            await session.flush()
    await view_screen(cb, session, user, t, oid)


@router.callback_query(F.data.regexp(r"^ol:unreg:\d+$"))
async def unregister(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    oid = arg(cb.data, 2)
    reg = await session.scalar(select(OlympiadReg).where(OlympiadReg.olympiad_id == oid, OlympiadReg.user_id == user.id))
    if reg:
        await session.delete(reg)
        await session.flush()
    await view_screen(cb, session, user, t, oid)


@router.callback_query(F.data.regexp(r"^ol:cert:\d+$"))
async def cert_start(cb: CallbackQuery, state: FSMContext, user: User) -> None:
    if user.role != Role.STUDENT.value:
        await cb.answer()
        return
    await state.set_state(OlForm.cert)
    await state.update_data(oid=arg(cb.data, 2))
    await show(cb, "📜 Sertifikatni rasm yoki fayl sifatida yuboring.\n(Bekor qilish: /cancel)")


@router.message(StateFilter(OlForm.cert), F.photo | F.document)
async def cert_got(message: Message, state: FSMContext, session: AsyncSession, user: User, t: Translator) -> None:
    data = await state.get_data()
    await state.clear()
    reg = await session.scalar(select(OlympiadReg).where(OlympiadReg.olympiad_id == data["oid"], OlympiadReg.user_id == user.id))
    if reg is None:
        await message.answer("❌ Avval olimpiadaga ro'yxatdan o'ting.")
        return
    if message.photo:
        reg.cert_file_id, reg.cert_type = message.photo[-1].file_id, "photo"
    else:
        reg.cert_file_id, reg.cert_type = message.document.file_id, "document"  # type: ignore[union-attr]
    await message.answer("✅ Sertifikat saqlandi.", reply_markup=kb([back_row(t, f"ol:v:{data['oid']}")]))
