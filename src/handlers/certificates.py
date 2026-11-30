"""Sertifikat berish (o'qituvchi/admin) va haqiqiyligini tekshirish."""
from html import escape

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.handlers.common import class_chooser, require_staff
from src.models import AuditLog, Certificate, User
from src.services import cabinet as svc
from src.services.school import parents_of, students_of
from src.states.forms import CertForm
from src.utils.common import arg, b, back_row, fmt_date, grid, kb, notify, today
from src.utils.i18n import Translator
from src.utils.ui import show

router = Router(name="certificates")


@router.callback_query(F.data == "cert:new")
async def new(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    if await require_staff(cb, user, t):
        await class_chooser(cb, session, t, "cert:cls", "📜 <b>Sertifikat qaysi sinf o'quvchisiga?</b>")


@router.callback_query(F.data.regexp(r"^cert:cls:\d+$"))
async def pick_student(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    if not await require_staff(cb, user, t):
        return
    students = await students_of(session, arg(cb.data, 2))
    if not students:
        await show(cb, "👨‍🎓 Bu sinfda o'quvchilar yo'q.", kb([back_row(t)]))
        return
    rows = grid([b(s.full_name[:24], f"cert:st:{s.id}") for s in students[:40]], 2)
    rows.append(back_row(t))
    await show(cb, "👨‍🎓 <b>O'quvchini tanlang</b>", kb(rows))


@router.callback_query(F.data.regexp(r"^cert:st:\d+$"))
async def ask_title(cb: CallbackQuery, state: FSMContext, user: User, t: Translator) -> None:
    if not await require_staff(cb, user, t):
        return
    await state.set_state(CertForm.title)
    await state.update_data(sid=arg(cb.data, 2))
    await show(cb, "✍️ Sertifikat sarlavhasini yuboring (masalan: <i>Matematika olimpiadasi, 1-o'rin</i>).\n(Bekor qilish: /cancel)")


@router.message(StateFilter(CertForm.title), F.text)
async def issue(message: Message, state: FSMContext, session: AsyncSession, user: User, bot: Bot, t: Translator) -> None:
    data = await state.get_data()
    await state.clear()
    student = await session.get(User, data["sid"])
    title = (message.text or "").strip()[:200]
    if student is None or not title:
        await message.answer("❌ Bajarilmadi (o'quvchi topilmadi yoki sarlavha bo'sh).")
        return
    cert = Certificate(user_id=student.id, title=title, kind="award", number=svc.new_certificate_number(), issued_by=user.id)
    session.add(cert)
    session.add(AuditLog(actor_telegram_id=user.telegram_id, action="certificate.issue", details=f"{student.telegram_id}:{cert.number}"))
    await session.flush()
    pdf = svc.build_certificate_pdf(student.full_name, title, cert.number, fmt_date(today()), user.full_name)
    caption = f"📜 {title}\n№ {cert.number}"
    try:
        await bot.send_document(student.telegram_id, BufferedInputFile(pdf, f"sertifikat_{cert.number}.pdf"), caption=caption)
    except Exception:
        pass
    await notify(bot, session, [student, *await parents_of(session, student.id)], f"📜 {student.full_name} sertifikat oldi: {title}")
    await message.answer_document(BufferedInputFile(pdf, f"sertifikat_{cert.number}.pdf"), caption=f"✅ Sertifikat berildi.\n{caption}",
                                  reply_markup=kb([[b("➕ Yana", "cert:new")], back_row(t)]))


@router.message(Command("tekshir"))
async def verify(message: Message, command: CommandObject, session: AsyncSession) -> None:
    number = (command.args or "").strip().upper()
    if not number:
        await message.answer("Format: <code>/tekshir S16-2026-ABC123</code>")
        return
    cert = await session.scalar(select(Certificate).where(Certificate.number == number))
    if cert is None:
        await message.answer("❌ Bunday raqamli sertifikat topilmadi.")
        return
    holder = await session.get(User, cert.user_id)
    if cert.kind != "award":
        await message.answer(f"⚠️ Bu sertifikatni o'quvchi o'zi yuklagan, maktab tomonidan <b>tasdiqlanmagan</b>.\n🏅 {escape(cert.title)}")
        return
    issuer = await session.get(User, cert.issued_by) if cert.issued_by else None
    await message.answer(
        f"✅ <b>Sertifikat haqiqiy</b>\n\n👤 {escape(holder.full_name if holder else '?')}\n🏅 {escape(cert.title)}\n"
        f"📅 {fmt_date(cert.created_at.date())}\n✍️ Bergan: {escape(issuer.full_name if issuer else '16-maktab')}\n№ {cert.number}"
    )
