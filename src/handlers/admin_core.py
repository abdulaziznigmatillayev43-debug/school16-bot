from html import escape

from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, FSInputFile, Message
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.ai.client import provider
from src.config import settings
from src.filters.admin import IsAdmin
from src.models import AiLog, Notification, Ticket, User
from src.services import analytics
from src.services.admin import AdminService
from src.services.backup import make_backup
from src.services.exports import build_pdf, build_xlsx
from src.states.forms import AdminReply
from src.utils.common import arg, b, back_row, fmt_date, kb, today, utcnow
from src.utils.i18n import Translator
from src.utils.ui import show

router = Router(name="admin_core")
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())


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
    await show(cb, text, kb([back_row(t)]))


@router.callback_query(F.data == "admin:analytics")
async def analytics_view(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    d = await analytics.collect(session)
    pct = f"{d['attendance_pct']:.0f}%" if d["attendance_pct"] is not None else "—"
    def block(items, fmt):  # noqa: ANN001
        return "\n".join(f"  {i + 1}. {escape(n)} — {fmt(v)}" for i, (n, v) in enumerate(items)) or "  —"
    text = (
        "📈 <b>Analytics</b>\n\n"
        f"👥 Jami: <b>{d['total']}</b>\n"
        f"🟢 DAU: <b>{d['dau']}</b> · WAU: {d['wau']} · MAU: {d['mau']}\n"
        f"✅ Davomat: <b>{pct}</b>\n🎫 Ochiq murojaatlar: {d['open_tickets']}\n\n"
        f"🏫 <b>Eng yaxshi sinflar</b> (o'rtacha baho)\n{block(d['top_classes'], lambda v: f'{v:.2f}')}\n\n"
        f"👩‍🏫 <b>Eng faol o'qituvchilar</b>\n{block(d['top_teachers'], lambda v: f'{v} ta')}\n\n"
        f"🏆 <b>Eng faol o'quvchilar</b>\n{block(d['top_students'], lambda v: f'{v} ball')}"
    )
    rows = [[b("📥 Excel", "admin:export:xlsx"), b("📄 PDF", "admin:export:pdf")], back_row(t)]
    await show(cb, text, kb(rows))


@router.callback_query(F.data.regexp(r"^admin:export:(xlsx|pdf)$"))
async def export(cb: CallbackQuery, session: AsyncSession) -> None:
    kind = (cb.data or "").split(":")[2]
    if not isinstance(cb.message, Message):
        await cb.answer()
        return
    stamp = fmt_date(today()).replace(".", "-")
    if kind == "xlsx":
        file = BufferedInputFile(await build_xlsx(session), f"school16_{stamp}.xlsx")
    else:
        file = BufferedInputFile(build_pdf(await analytics.collect(session), fmt_date(today())), f"school16_{stamp}.pdf")
    await cb.message.answer_document(file, caption="📊 Hisobot tayyor")
    await cb.answer()


@router.callback_query(F.data == "admin:backup")
async def backup(cb: CallbackQuery, t: Translator) -> None:
    path = make_backup()
    if path is None:
        await show(
            cb,
            "💾 <b>Backup</b>\n\nPostgreSQL ishlatilmoqda. Server terminalida:\n"
            "<code>docker compose exec postgres pg_dump -U school school16 > backup.sql</code>",
            kb([back_row(t)]),
        )
        return
    if isinstance(cb.message, Message):
        await cb.message.answer_document(FSInputFile(path), caption="💾 Baza nusxasi (SQLite)")
    await cb.answer("✅ Backup yaratildi")


@router.callback_query(F.data == "admin:ai")
async def ai_status(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    name = provider()
    total = await session.scalar(select(func.count()).select_from(AiLog)) or 0
    today_start = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    used = await session.scalar(select(func.count()).select_from(AiLog).where(AiLog.created_at >= today_start)) or 0
    models = {"anthropic": settings.anthropic_model, "openai": settings.openai_model, "gemini": settings.gemini_model}
    state = f"🟢 Ulangan: <b>{name}</b> ({models[name]})" if name else (
        "🔴 AI kaliti sozlanmagan.\n<code>.env</code> ga <code>GEMINI_API_KEY=...</code> "
        "(yoki ANTHROPIC_API_KEY / OPENAI_API_KEY) qo'shing va botni qayta ishga tushiring."
    )
    text = (
        f"🤖 <b>AI modullar</b>\n\n{state}\n\n📨 Bugungi so'rovlar: {used}\n📚 Jami: {total}\n"
        f"⏳ Foydalanuvchi limiti: {settings.ai_daily_limit} ta/kun\n\n"
        "Modullar: Assistant, Tutor, Math Solver, Essay, Grammar Checker, Quiz Generator.\n"
        "🌐 Tarjimon kalitsiz ham ishlaydi."
    )
    await show(cb, text, kb([back_row(t)]))


# ---------- o'qituvchilarni tasdiqlash ----------
@router.callback_query(F.data == "admin:teachers")
async def teachers(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    pending = await AdminService(session).users.unverified_teachers()
    if not pending:
        await show(cb, "✅ Tasdiqlanishi kutilayotgan o'qituvchilar yo'q.", kb([back_row(t)]))
        return
    rows = [[b(f"✅ {u.full_name}", f"admin:verify:{u.telegram_id}")] for u in pending]
    rows.append(back_row(t))
    await show(cb, "👩‍🏫 <b>Tasdiqlash kutilmoqda</b>", kb(rows))


@router.callback_query(F.data.regexp(r"^admin:verify:\d+$"))
async def verify(cb: CallbackQuery, session: AsyncSession, bot: Bot, t: Translator) -> None:
    teacher_tid = arg(cb.data, 2)
    teacher = await AdminService(session).verify_teacher(cb.from_user.id, teacher_tid)
    if teacher is None:
        await cb.answer("❌ Topilmadi", show_alert=True)
        return
    session.add(Notification(user_id=teacher.id, text="Akkauntingiz administrator tomonidan tasdiqlandi"))
    try:
        await bot.send_message(teacher_tid, "✅ Akkauntingiz administrator tomonidan tasdiqlandi. Endi o'qituvchi funksiyalaridan foydalanishingiz mumkin.")
    except Exception:
        pass
    await cb.answer("✅ Tasdiqlandi")
    await teachers(cb, session, t)


# ---------- murojaatlar ----------
@router.callback_query(F.data == "admin:tickets")
async def tickets(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    open_items = await AdminService(session).tickets.open_tickets()
    if not open_items:
        await show(cb, "✅ Ochiq murojaatlar yo'q.", kb([back_row(t)]))
        return
    text = "🎫 <b>Ochiq murojaatlar</b>\n\n" + "\n\n".join(
        f"<code>{x.tracking_id}</code> • {x.kind}\n{escape(x.text[:200])}" for x in open_items
    )
    rows = [[b(f"💬 {x.tracking_id}", f"admin:reply:{x.id}"), b("🟢 Yopish", f"admin:close:{x.id}")] for x in open_items]
    rows.append(back_row(t))
    await show(cb, text, kb(rows))


@router.callback_query(F.data.regexp(r"^admin:close:\d+$"))
async def close_ticket(cb: CallbackQuery, session: AsyncSession, bot: Bot, t: Translator) -> None:
    ticket = await AdminService(session).close_ticket(cb.from_user.id, arg(cb.data, 2))
    if ticket is None:
        await cb.answer("❌ Topilmadi", show_alert=True)
        return
    owner = await session.get(User, ticket.user_id)
    if owner:
        try:
            await bot.send_message(owner.telegram_id, f"🟢 Murojaatingiz <code>{ticket.tracking_id}</code> yopildi.")
        except Exception:
            pass
    await cb.answer("🟢 Yopildi")
    await tickets(cb, session, t)


@router.callback_query(F.data.regexp(r"^admin:reply:\d+$"))
async def reply_start(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminReply.text)
    await state.update_data(tid=arg(cb.data, 2))
    await show(cb, "💬 Javob matnini yozing (foydalanuvchiga yuboriladi).\n(Bekor qilish: /cancel)")


@router.message(StateFilter(AdminReply.text), F.text)
async def reply_send(message: Message, state: FSMContext, session: AsyncSession, bot: Bot, t: Translator) -> None:
    data = await state.get_data()
    await state.clear()
    ticket = await session.get(Ticket, data["tid"])
    owner = await session.get(User, ticket.user_id) if ticket else None
    if ticket is None or owner is None:
        await message.answer("❌ Murojaat topilmadi.")
        return
    text = escape((message.text or "").strip()[:1500])
    session.add(Notification(user_id=owner.id, text=f"Murojaatingizga javob ({ticket.tracking_id})"))
    try:
        await bot.send_message(owner.telegram_id, f"💬 <b>Murojaatingizga javob</b> (<code>{ticket.tracking_id}</code>)\n\n{text}")
        await message.answer("✅ Javob yuborildi.", reply_markup=kb([back_row(t, "admin:tickets")]))
    except Exception:
        await message.answer("❌ Foydalanuvchiga yetkazib bo'lmadi.", reply_markup=kb([back_row(t, "admin:tickets")]))
