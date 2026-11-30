from html import escape

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from src.filters.admin import IsAdmin
from src.keyboards.main import back_keyboard, btn, panel_keyboard
from src.models import Role, User
from src.services.admin import AdminService
from src.services.content import AnnouncementService
from src.states.forms import NewsForm
from src.utils.i18n import Translator
from src.utils.ui import show

router = Router(name="admin")
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())


@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext, user: User, t: Translator) -> None:
    await state.clear()
    user.role, user.is_verified = Role.ADMIN.value, True
    await message.answer(t("panel_admin"), reply_markup=panel_keyboard(Role.ADMIN.value, t))


@router.callback_query(F.data == "admin:stats")
async def stats(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    s = await AdminService(session).stats()
    roles = s["by_role"]
    text = (
        "📊 <b>Statistika</b>\n\n"
        f"👥 Foydalanuvchilar: <b>{s['users']}</b>\n"
        f"👨‍🎓 O'quvchilar: {roles.get('student', 0)}\n"
        f"👩‍🏫 O'qituvchilar: {roles.get('teacher', 0)}\n"
        f"👨‍👩‍👧 Ota-onalar: {roles.get('parent', 0)}\n\n"
        f"🎫 Ochiq murojaatlar: <b>{s['open_tickets']}</b>\n"
        f"📢 Yangiliklar: {s['announcements']}"
    )
    await show(cb, text, back_keyboard(t))


@router.callback_query(F.data == "admin:news_new")
async def news_new(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(NewsForm.title)
    await show(cb, "📝 Yangilik sarlavhasini yuboring (maks. 100 belgi).\n(Bekor qilish: /cancel)")


@router.message(NewsForm.title, F.text)
async def news_title(message: Message, state: FSMContext) -> None:
    title = (message.text or "").strip()
    if len(title) > 100:
        await message.answer("⚠️ Sarlavha 100 belgidan oshmasin.")
        return
    await state.update_data(title=title)
    await state.set_state(NewsForm.body)
    await message.answer("✍️ Endi yangilik matnini yuboring (maks. 1000 belgi).")


@router.message(NewsForm.body, F.text)
async def news_body(
    message: Message, state: FSMContext, session: AsyncSession, user: User, t: Translator
) -> None:
    body = (message.text or "").strip()
    if len(body) > 1000:
        await message.answer("⚠️ Matn 1000 belgidan oshmasin.")
        return
    title = (await state.get_data())["title"]
    await AnnouncementService(session).create(user, title, body)
    await state.clear()
    await message.answer("✅ Yangilik e'lon qilindi.", reply_markup=back_keyboard(t))


@router.callback_query(F.data == "admin:teachers")
async def teachers(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    pending = await AdminService(session).users.unverified_teachers()
    if not pending:
        await show(cb, "✅ Tasdiqlanishi kutilayotgan o'qituvchilar yo'q.", back_keyboard(t))
        return
    rows = [[btn(f"✅ {u.full_name}", f"admin:verify:{u.telegram_id}")] for u in pending]
    rows.append([btn(t("back"), "nav:panel")])
    await show(cb, "👩‍🏫 <b>Tasdiqlash kutilmoqda</b>", InlineKeyboardMarkup(inline_keyboard=rows))


@router.callback_query(F.data.startswith("admin:verify:"))
async def verify(cb: CallbackQuery, session: AsyncSession, bot: Bot, t: Translator) -> None:
    teacher_tid = int((cb.data or "").rsplit(":", 1)[1])
    teacher = await AdminService(session).verify_teacher(cb.from_user.id, teacher_tid)
    if teacher is None:
        await cb.answer("❌ Topilmadi", show_alert=True)
        return
    try:
        await bot.send_message(teacher_tid, "✅ Akkauntingiz administrator tomonidan tasdiqlandi.")
    except Exception:
        pass
    await cb.answer("✅ Tasdiqlandi")
    await teachers(cb, session, t)


@router.callback_query(F.data == "admin:tickets")
async def tickets(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    open_items = await AdminService(session).tickets.open_tickets()
    if not open_items:
        await show(cb, "✅ Ochiq murojaatlar yo'q.", back_keyboard(t))
        return
    text = "🎫 <b>Ochiq murojaatlar</b>\n\n" + "\n\n".join(
        f"<code>{x.tracking_id}</code> • {x.kind}\n{escape(x.text[:200])}" for x in open_items
    )
    rows = [[btn(f"🟢 Yopish {x.tracking_id}", f"admin:close:{x.id}")] for x in open_items]
    rows.append([btn(t("back"), "nav:panel")])
    await show(cb, text, InlineKeyboardMarkup(inline_keyboard=rows))


@router.callback_query(F.data.startswith("admin:close:"))
async def close_ticket(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    ticket_id = int((cb.data or "").rsplit(":", 1)[1])
    if await AdminService(session).close_ticket(cb.from_user.id, ticket_id) is None:
        await cb.answer("❌ Topilmadi", show_alert=True)
        return
    await cb.answer("🟢 Yopildi")
    await tickets(cb, session, t)
