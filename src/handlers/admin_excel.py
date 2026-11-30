"""Excel orqali dars jadvalini ommaviy yuklash (admin)."""
import io
from html import escape

from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from src.filters.admin import IsAdmin
from src.models import AuditLog, User
from src.services.schedule_import import MAX_BYTES, apply_import, build_export, build_template, norm_class, parse_workbook
from src.services.school import audience, get_classes
from src.states.forms import SchImport
from src.utils.common import b, back_row, fmt_date, kb, notify, today
from src.utils.i18n import Translator
from src.utils.ui import show

router = Router(name="admin_excel")
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())

INTRO = (
    "📥 <b>Excel orqali dars jadvali</b>\n\n"
    "1. «Shablon»ni yuklab oling va to'ldiring (yoki «Joriy jadval»ni oling, o'zgartiring).\n"
    "2. Tayyor <b>.xlsx</b> faylni shu botga yuboring (admin istalgan vaqtda yubora oladi).\n"
    "3. Bot har sinf uchun jadvalni tahlil qiladi, siz tasdiqlaysiz — hammasi joylashadi.\n\n"
    "<b>Fayl ko'rinishi:</b> har sinf uchun alohida varaq (varaq nomi = sinf, masalan <code>9-A</code>), "
    "birinchi qatorda kunlar, pastda darslar. Yoki bitta varaqda ustunlar: <code>Sinf | Kun | № | Fan | Vaqt</code>."
)


@router.callback_query(F.data == "admin:schxl")
async def menu(cb: CallbackQuery, state: FSMContext, t: Translator) -> None:
    await state.clear()
    rows = [
        [b("📄 Shablon", "admin:schxl_tpl"), b("📤 Joriy jadval", "admin:schxl_exp")],
        [b("📎 Fayl yuborish", "admin:schxl_up")],
        back_row(t, "admin:sch"),
    ]
    await show(cb, INTRO, kb(rows))


@router.callback_query(F.data == "admin:schxl_tpl")
async def template(cb: CallbackQuery) -> None:
    if isinstance(cb.message, Message):
        await cb.message.answer_document(BufferedInputFile(build_template(), "jadval_shablon.xlsx"), caption="📄 To'ldirish uchun shablon")
    await cb.answer()


@router.callback_query(F.data == "admin:schxl_exp")
async def export(cb: CallbackQuery, session: AsyncSession) -> None:
    if isinstance(cb.message, Message):
        data = await build_export(session)
        name = f"jadval_{fmt_date(today()).replace('.', '-')}.xlsx"
        await cb.message.answer_document(BufferedInputFile(data, name), caption="📤 Joriy dars jadvali (qayta yuklash mumkin)")
    await cb.answer()


@router.callback_query(F.data == "admin:schxl_up")
async def upload_prompt(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(SchImport.file)
    await show(cb, "📎 <b>.xlsx</b> faylni yuboring.\n(Bekor qilish: /cancel)")


async def _preview(message: Message, state: FSMContext, session: AsyncSession, bot: Bot) -> None:
    doc = message.document
    name = doc.file_name or "fayl.xlsx"
    if not name.lower().endswith(".xlsx"):
        await message.answer("⚠️ Faqat <b>.xlsx</b> (Excel 2007+) fayl qabul qilinadi. «.xls» bo'lsa, Excelda «Saqlash → .xlsx» qiling.")
        return
    if doc.file_size and doc.file_size > MAX_BYTES:
        await message.answer("⚠️ Fayl juda katta (maks. 5 MB).")
        return
    buf = io.BytesIO()
    await bot.download(doc, destination=buf)
    try:
        result = parse_workbook(buf.getvalue())
    except ValueError as exc:
        await message.answer(f"❌ {escape(str(exc))}")
        return
    existing = {norm_class(c.name) for c in await get_classes(session)}
    lines = []
    for cname, days in list(result.classes.items())[:25]:
        lessons = sum(text.count("\n") + 1 for text in days.values())
        mark = "✅" if norm_class(cname) in existing else "🆕"
        lines.append(f"{mark} <b>{escape(cname)}</b> — {len(days)} kun, {lessons} dars")
    more = f"\n… va yana {len(result.classes) - 25} ta sinf" if len(result.classes) > 25 else ""
    warn = "".join(f"\n⚠️ {escape(w)}" for w in result.warnings[:5])
    await state.set_state(SchImport.confirm)
    await state.update_data(classes={n: {str(k): v for k, v in d.items()} for n, d in result.classes.items()}, file=name)
    rows = [
        [b("✅ Joylashtirish", "admin:xl_apply:merge")],
        [b("♻️ To'liq almashtirish", "admin:xl_apply:replace")],
        [b("❌ Bekor qilish", "admin:xl_cancel")],
    ]
    await message.answer(
        f"📥 <b>{escape(name)}</b> tahlil qilindi:\n\n" + "\n".join(lines) + more + warn
        + "\n\n✅ — mavjud sinf, 🆕 — yangi sinf (avtomatik yaratiladi)\n\n"
        "<b>Joylashtirish</b>: faqat fayldagi kunlar yangilanadi.\n"
        "<b>To'liq almashtirish</b>: fayldagi sinflarning fayl'da yo'q kunlari ham tozalanadi.",
        reply_markup=kb(rows),
    )


@router.message(StateFilter(SchImport.file), F.document)
async def got_file_in_state(message: Message, state: FSMContext, session: AsyncSession, bot: Bot) -> None:
    await _preview(message, state, session, bot)


@router.message(StateFilter(None), F.document)
async def got_file_anytime(message: Message, state: FSMContext, session: AsyncSession, bot: Bot) -> None:
    """Admin istalgan vaqtda .xlsx yuborsa, avtomatik tahlil qilinadi."""
    name = (message.document.file_name or "").lower() if message.document else ""
    if name.endswith((".xlsx", ".xls")):
        await _preview(message, state, session, bot)


@router.callback_query(StateFilter(SchImport.confirm), F.data.regexp(r"^admin:xl_apply:(merge|replace)$"))
async def apply(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, bot: Bot, t: Translator) -> None:
    replace = (cb.data or "").endswith("replace")
    data = await state.get_data()
    await state.clear()
    classes = {n: {int(k): v for k, v in d.items()} for n, d in data["classes"].items()}
    summary = await apply_import(session, classes, replace)
    session.add(AuditLog(actor_telegram_id=user.telegram_id, action="schedule.import", details=f"{data.get('file')}: {len(classes)} sinf"))
    await show(cb, "⏳ Joylashtirildi, sinflarga xabar yuborilmoqda...")
    for cid, _ in summary.touched:
        await notify(bot, session, await audience(session, cid), "🗓 Dars jadvali yangilandi")
    text = f"✅ <b>Tayyor!</b> {len(summary.touched)} ta sinf, {summary.days} ta kun jadvali joylashtirildi."
    if summary.created:
        text += "\n🆕 Yangi sinflar: " + escape(", ".join(summary.created))
    text += "\n\n⚠️ Yangi sinflarda o'quvchilar Profil › Sinfni tanlash orqali sinfini tanlashi kerak." if summary.created else ""
    if isinstance(cb.message, Message):
        await cb.message.answer(text, reply_markup=kb([[b("📆 Jadvalni ko'rish", "admin:sch")], back_row(t)]))


@router.callback_query(F.data == "admin:xl_cancel")
async def cancel(cb: CallbackQuery, state: FSMContext, t: Translator) -> None:
    await state.clear()
    await show(cb, "↩️ Bekor qilindi.", kb([back_row(t, "admin:sch")]))
