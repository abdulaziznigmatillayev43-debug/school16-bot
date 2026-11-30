"""Shaxsiy kabinet: login/parol bilan himoyalangan shaxsiy bo'lim (o'quvchi va ota-ona)."""
from html import escape

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, InlineKeyboardMarkup, Message
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models import Certificate, OlympiadReg, Role, User
from src.services import cabinet as svc
from src.services.school import children_of
from src.states.forms import CabForm, CertForm
from src.utils.common import b, back_row, fmt_date, kb, utcnow
from src.utils.i18n import Translator
from src.utils.ui import show

router = Router(name="cabinet")
ROLES = (Role.STUDENT.value, Role.PARENT.value)
MAX_SELF_CERTS = 20


async def _try_delete(message: Message) -> None:
    """Parol yozilgan xabarni chatdan o'chiradi (xavfsizlik uchun)."""
    try:
        await message.delete()
    except Exception:  # 48 soatdan eski yoki huquq yo'q bo'lishi mumkin
        pass


# ---------- ekran yig'uvchilar (matn, klaviatura) ----------
def _dashboard_kb(user: User, st: User, t: Translator, many_kids: bool) -> InlineKeyboardMarkup:
    sid = st.id
    rows = [
        [b("📊 Baholar", f"cab:gr:{sid}"), b("✅ Davomat", f"cab:att:{sid}")],
        [b("📝 Uy vazifalari", f"cab:hw:{sid}"), b("🏆 Reyting", f"cab:rt:{sid}")],
        [b("📜 Sertifikatlar", f"cab:cs:{sid}")],
    ]
    if many_kids:
        rows.append([b("👥 Farzandni almashtirish", "cab:open")])
    rows.append([b("🔑 Parolni o'zgartirish", "cab:chpass"), b("🚪 Chiqish", "cab:logout")])
    rows.append(back_row(t))
    return kb(rows)


async def home_payload(session: AsyncSession, user: User, t: Translator) -> tuple[str, InlineKeyboardMarkup]:
    if user.role == Role.STUDENT.value:
        return await svc.dashboard_text(session, user), _dashboard_kb(user, user, t, False)
    kids = await children_of(session, user.id)
    if not kids:
        return (
            "👨‍👩‍👧 Farzandingiz ulanmagan.\n\nFarzandingiz botda <b>O'quvchi</b> sifatida kirib, Profil bo'limidagi ulanish "
            "kodini sizga beradi.",
            kb([[b("⚙️ Profil", "profile:menu")], back_row(t)]),
        )
    if len(kids) == 1:
        return await svc.dashboard_text(session, kids[0]), _dashboard_kb(user, kids[0], t, False)
    rows = [[b(f"👤 {k.full_name}", f"cab:h:{k.id}")] for k in kids]
    rows.append(back_row(t))
    return "🪪 <b>Shaxsiy kabinet</b>\n\nFarzandni tanlang:", kb(rows)


# ---------- kirish darvozasi ----------
async def _login_screen(cb: CallbackQuery, state: FSMContext, user: User, t: Translator) -> None:
    if not user.cabinet_login:
        await show(
            cb,
            "🪪 <b>Shaxsiy kabinet</b>\n\nBaholar, davomat, uy vazifalari, reyting va sertifikatlaringiz bir joyda.\n\n"
            "Kabinet <b>login va parol</b> bilan himoyalanadi. Avval login va parol yarating.",
            kb([[b("🔐 Kabinet yaratish", "cab:setup")], back_row(t)]),
        )
        return
    mins = svc.locked_minutes(user)
    if mins:
        await show(cb, f"🔒 Ko'p marta noto'g'ri urinish. Kabinet <b>{mins} daqiqaga</b> qulflandi.", kb([back_row(t)]))
        return
    await state.set_state(CabForm.login)
    await show(cb, "🔐 <b>Kabinetga kirish</b>\n\nLoginingizni yuboring.\n(Bekor qilish: /cancel)", kb([back_row(t)]))


async def _gate(cb: CallbackQuery, state: FSMContext, user: User, t: Translator) -> bool:
    if user.role not in ROLES:
        await cb.answer(t("no_access"), show_alert=True)
        return False
    if not svc.session_active(user):
        await _login_screen(cb, state, user, t)
        return False
    user.cabinet_session_until = utcnow() + svc.SESSION  # faol bo'lsa sessiya uzayadi
    return True


@router.callback_query(F.data == "cab:open")
async def open_(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, t: Translator) -> None:
    await state.clear()
    if user.role not in ROLES:
        await cb.answer(t("no_access"), show_alert=True)
        return
    if svc.session_active(user):
        text, markup = await home_payload(session, user, t)
        await show(cb, text, markup)
    else:
        await _login_screen(cb, state, user, t)


@router.callback_query(F.data.regexp(r"^cab:h:\d+$"))
async def home_for(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, t: Translator) -> None:
    if not await _gate(cb, state, user, t):
        return
    st = await svc.allowed_target(session, user, int((cb.data or "").split(":")[2]))
    if st is None:
        await cb.answer(t("no_access"), show_alert=True)
        return
    many = user.role == Role.PARENT.value and len(await children_of(session, user.id)) > 1
    await show(cb, await svc.dashboard_text(session, st), _dashboard_kb(user, st, t, many))


# ---------- ro'yxatdan o'tish (login/parol yaratish) ----------
@router.callback_query(F.data == "cab:setup")
async def setup(cb: CallbackQuery, state: FSMContext, user: User, t: Translator) -> None:
    if user.role not in ROLES:
        await cb.answer(t("no_access"), show_alert=True)
        return
    if user.cabinet_login:
        await _login_screen(cb, state, user, t)
        return
    await state.set_state(CabForm.new_login)
    await show(
        cb,
        "🆔 <b>Login yarating</b>\n\n4-20 belgi: kichik lotin harflari, raqamlar, <code>.</code> yoki <code>_</code> "
        "(masalan: <code>ali_2010</code>).\n(Bekor qilish: /cancel)",
    )


@router.message(StateFilter(CabForm.new_login), F.text)
async def new_login(message: Message, state: FSMContext, session: AsyncSession, user: User) -> None:
    login = (message.text or "").strip().lower()
    if err := svc.validate_login(login):
        await message.answer(f"⚠️ {err}")
        return
    if await svc.login_taken(session, login):
        await message.answer("⚠️ Bu login band. Boshqasini tanlang.")
        return
    await state.update_data(login=login)
    await state.set_state(CabForm.new_pass)
    await message.answer(
        "🔑 Endi <b>parol</b> yarating (kamida 6 belgi).\n🛡 Xavfsizlik uchun parol yozilgan xabar chatdan o'chiriladi.\n"
        "(Bekor qilish: /cancel)"
    )


@router.message(StateFilter(CabForm.new_pass), F.text)
async def new_pass(message: Message, state: FSMContext, session: AsyncSession, user: User, t: Translator) -> None:
    password = message.text or ""
    login = (await state.get_data())["login"]
    await _try_delete(message)
    if err := svc.validate_password(password, login):
        await message.answer(f"⚠️ {err}")
        return
    if await svc.login_taken(session, login, exclude_id=user.id):
        await state.clear()
        await message.answer("⚠️ Bu login endigina band bo'ldi. Qaytadan urinib ko'ring.")
        return
    user.cabinet_login, user.cabinet_hash = login, await svc.ahash(password)
    svc.start_session(user)
    await state.clear()
    await message.answer(
        f"✅ Kabinet yaratildi!\n\n🆔 Login: <code>{escape(login)}</code>\n"
        "Parolni hech kimga bermang. Kabinet 2 soat harakatsiz qolsa, qayta kirish so'raladi.",
        reply_markup=kb([[b("🪪 Kabinetni ochish", "cab:open")]]),
    )


# ---------- kirish (login + parol) ----------
@router.message(StateFilter(CabForm.login), F.text)
async def login_step(message: Message, state: FSMContext) -> None:
    await state.update_data(login=(message.text or "").strip().lower())
    await state.set_state(CabForm.password)
    await message.answer("🔑 Parolingizni yuboring (xabar o'chiriladi).")


@router.message(StateFilter(CabForm.password), F.text)
async def password_step(message: Message, state: FSMContext, session: AsyncSession, user: User, t: Translator) -> None:
    password = message.text or ""
    login = (await state.get_data()).get("login", "")
    await _try_delete(message)
    if mins := svc.locked_minutes(user):
        await state.clear()
        await message.answer(f"🔒 Kabinet {mins} daqiqaga qulflangan.")
        return
    if login == user.cabinet_login and await svc.averify(password, user.cabinet_hash):
        svc.start_session(user)
        await state.clear()
        text, markup = await home_payload(session, user, t)
        await message.answer("✅ Xush kelibsiz!\n\n" + text, reply_markup=markup)
        return
    left = svc.register_fail(user)
    if left == 0:
        await state.clear()
        await message.answer(f"🔒 5 marta noto'g'ri. Kabinet <b>{int(svc.LOCK.total_seconds() // 60)} daqiqaga</b> qulflandi.")
        return
    await state.set_state(CabForm.login)
    await message.answer(f"❌ Login yoki parol noto'g'ri. Qolgan urinishlar: <b>{left}</b>.\n\nLoginni qaytadan yuboring.")


# ---------- bo'limlar ----------
@router.callback_query(F.data.regexp(r"^cab:(gr|att|hw|rt|cs):\d+$"))
async def section(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, t: Translator) -> None:
    if not await _gate(cb, state, user, t):
        return
    _, kind, sid_raw = (cb.data or "").split(":")
    st = await svc.allowed_target(session, user, int(sid_raw))
    if st is None:
        await cb.answer(t("no_access"), show_alert=True)
        return
    back = back_row(t, f"cab:h:{st.id}")
    if kind == "cs":
        items = await svc.certificate_items(session, st)
        rows = [[b(f"📜 {i['title'][:35]}", i["cb"])] for i in items]
        if user.role == Role.STUDENT.value:
            rows.append([b("➕ O'zim yuklayman", "cab:cadd")])
        rows.append(back)
        lines = [f"• {escape(i['title'])} · {fmt_date(i['date'].date()) if i['date'] else ''}" for i in items]
        text = "📜 <b>Sertifikatlar</b>\n\n" + ("\n".join(lines) if lines else "<i>Hozircha sertifikat yo'q.</i>")
        await show(cb, text + "\n\nOchish uchun tanlang 👇" if items else text, kb(rows))
        return
    builders = {"gr": svc.grades_text, "att": svc.attendance_text, "hw": svc.homework_text, "rt": svc.rating_text}
    await show(cb, await builders[kind](session, st), kb([back]))


# ---------- sertifikatni ochish ----------
async def _send_cert_file(cb: CallbackQuery, file_id: str, file_type: str | None, caption: str) -> None:
    if not isinstance(cb.message, Message):
        return
    send = {"photo": cb.message.answer_photo}.get(file_type or "", cb.message.answer_document)
    await send(file_id, caption=caption)


@router.callback_query(F.data.regexp(r"^cab:cert:\d+$"))
async def open_cert(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, t: Translator) -> None:
    if not await _gate(cb, state, user, t):
        return
    cert = await session.get(Certificate, int((cb.data or "").split(":")[2]))
    st = await svc.allowed_target(session, user, cert.user_id) if cert else None
    if cert is None or st is None:
        await cb.answer(t("no_access"), show_alert=True)
        return
    if cert.file_id:
        await _send_cert_file(cb, cert.file_id, cert.file_type, f"📜 {cert.title}\n№ {cert.number}")
    elif isinstance(cb.message, Message):
        issuer = await session.get(User, cert.issued_by) if cert.issued_by else None
        pdf = svc.build_certificate_pdf(st.full_name, cert.title, cert.number, fmt_date(cert.created_at.date()), issuer.full_name if issuer else "16-maktab")
        await cb.message.answer_document(BufferedInputFile(pdf, f"sertifikat_{cert.number}.pdf"), caption=f"📜 {cert.title}\n№ {cert.number}")
    await cb.answer()


@router.callback_query(F.data.regexp(r"^cab:ocert:\d+$"))
async def open_olympiad_cert(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, t: Translator) -> None:
    if not await _gate(cb, state, user, t):
        return
    reg = await session.get(OlympiadReg, int((cb.data or "").split(":")[2]))
    st = await svc.allowed_target(session, user, reg.user_id) if reg else None
    if reg is None or st is None or not reg.cert_file_id:
        await cb.answer(t("no_access"), show_alert=True)
        return
    await _send_cert_file(cb, reg.cert_file_id, reg.cert_type, "🎓 Olimpiada sertifikati")
    await cb.answer()


# ---------- o'quvchi o'zi sertifikat yuklaydi ----------
@router.callback_query(F.data == "cab:cadd")
async def cert_add(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, t: Translator) -> None:
    if not await _gate(cb, state, user, t):
        return
    if user.role != Role.STUDENT.value:
        await cb.answer(t("no_access"), show_alert=True)
        return
    count = await session.scalar(select(func.count()).select_from(Certificate).where(Certificate.user_id == user.id, Certificate.kind == "self")) or 0
    if count >= MAX_SELF_CERTS:
        await cb.answer("❌ Yuklash limiti tugagan.", show_alert=True)
        return
    await state.set_state(CertForm.self_file)
    await show(cb, "📎 Sertifikatni rasm yoki hujjat sifatida yuboring.\n(Bekor qilish: /cancel)")


@router.message(StateFilter(CertForm.self_file), F.photo | F.document)
async def cert_add_file(message: Message, state: FSMContext) -> None:
    if message.photo:
        await state.update_data(file_id=message.photo[-1].file_id, file_type="photo")
    else:
        await state.update_data(file_id=message.document.file_id, file_type="document")  # type: ignore[union-attr]
    await state.set_state(CertForm.self_title)
    await message.answer("✍️ Sertifikat nomini yozing (masalan: Ingliz tili IELTS 6.5).")


@router.message(StateFilter(CertForm.self_title), F.text)
async def cert_add_title(message: Message, state: FSMContext, session: AsyncSession, user: User, t: Translator) -> None:
    data = await state.get_data()
    await state.clear()
    session.add(Certificate(
        user_id=user.id, title=(message.text or "").strip()[:200], kind="self", number=svc.new_certificate_number(),
        file_id=data["file_id"], file_type=data["file_type"],
    ))
    await message.answer("✅ Sertifikat kabinetingizga qo'shildi.\n<i>Eslatma: o'zi yuklangan sertifikat maktab tomonidan tasdiqlanmagan hisoblanadi.</i>",
                         reply_markup=kb([[b("📜 Sertifikatlarim", f"cab:cs:{user.id}")]]))


# ---------- parol almashtirish va chiqish ----------
@router.callback_query(F.data == "cab:chpass")
async def change_password(cb: CallbackQuery, state: FSMContext, user: User, t: Translator) -> None:
    if not await _gate(cb, state, user, t):
        return
    await state.set_state(CabForm.change)
    await show(cb, "🔑 Yangi parolni yuboring (kamida 6 belgi, xabar o'chiriladi).\n(Bekor qilish: /cancel)")


@router.message(StateFilter(CabForm.change), F.text)
async def change_password_do(message: Message, state: FSMContext, user: User, t: Translator) -> None:
    password = message.text or ""
    await _try_delete(message)
    if err := svc.validate_password(password, user.cabinet_login):
        await message.answer(f"⚠️ {err}")
        return
    user.cabinet_hash = await svc.ahash(password)
    await state.clear()
    await message.answer("✅ Parol o'zgartirildi.", reply_markup=kb([[b("🪪 Kabinet", "cab:open")]]))


@router.callback_query(F.data == "cab:logout")
async def logout(cb: CallbackQuery, state: FSMContext, user: User, t: Translator) -> None:
    await state.clear()
    user.cabinet_session_until = None
    await show(cb, "🚪 Kabinetdan chiqdingiz.", kb([[b("🔐 Qayta kirish", "cab:open")], back_row(t)]))
