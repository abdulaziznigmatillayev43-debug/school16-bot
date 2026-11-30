from datetime import date, timedelta
from html import escape

from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.filters.admin import IsAdmin
from src.models import (
    Announcement,
    Attendance,
    AuditLog,
    Grade,
    Homework,
    Quiz,
    Role,
    Schedule,
    ScheduleChange,
    SchoolClass,
    Subject,
    User,
)
from src.services.cabinet import reset_credentials
from src.services.schedule import copy_class, copy_day, set_day, set_week
from src.services.school import audience, class_name, get_classes, get_subjects
from src.states.forms import NameForm, SchForm, UserSearch
from src.utils.common import ROLE_NAMES, WEEKDAYS, WEEKDAYS_SHORT, arg, b, back_row, grid, kb, notify, today
from src.utils.i18n import Translator
from src.utils.schedparse import WEEK_HELP, parse_week
from src.utils.ui import show

router = Router(name="admin_school")
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())


async def _count(session: AsyncSession, model, *conds) -> int:  # noqa: ANN001
    return await session.scalar(select(func.count()).select_from(model).where(*conds)) or 0


# ---------- sinflar ----------
async def classes_screen(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    classes = await get_classes(session)
    rows = [[b(f"🗑 {c.name}", f"admin:cdel:{c.id}")] for c in classes]
    rows.append([b("➕ Sinf qo'shish", "admin:cnew")])
    rows.append(back_row(t))
    text = "🏫 <b>Sinflar</b>\n\n" + (", ".join(escape(c.name) for c in classes) or "<i>Hali sinf yo'q.</i>")
    await show(cb, text + "\n\n<i>O'chirish uchun sinf nomini bosing.</i>", kb(rows))


@router.callback_query(F.data == "admin:classes")
async def classes(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    await classes_screen(cb, session, t)


@router.callback_query(F.data == "admin:cnew")
async def class_new(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(NameForm.name)
    await state.update_data(kind="class")
    await show(cb, "🏫 Sinf nomini yuboring (masalan: <code>9-A</code>). Bir nechtasini vergul bilan yuborishingiz mumkin.\n(Bekor qilish: /cancel)")


@router.callback_query(F.data.regexp(r"^admin:cdel:\d+$"))
async def class_del(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    cid = arg(cb.data, 2)
    used = (
        await _count(session, User, User.class_id == cid) + await _count(session, Homework, Homework.class_id == cid)
        + await _count(session, Quiz, Quiz.class_id == cid) + await _count(session, Attendance, Attendance.class_id == cid)
        + await _count(session, Announcement, Announcement.class_id == cid)
    )
    if used:
        await cb.answer("❌ Bu sinfda o'quvchilar yoki ma'lumotlar bor, o'chirib bo'lmaydi.", show_alert=True)
        return
    for row in (await session.scalars(select(Schedule).where(Schedule.class_id == cid))).all():
        await session.delete(row)
    c = await session.get(SchoolClass, cid)
    if c:
        await session.delete(c)
    await session.flush()
    await cb.answer("🗑 O'chirildi")
    await classes_screen(cb, session, t)


# ---------- fanlar ----------
async def subjects_screen(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    subjects = await get_subjects(session)
    rows = [[b(f"🗑 {s.name}", f"admin:sdel:{s.id}")] for s in subjects]
    rows.append([b("➕ Fan qo'shish", "admin:snew")])
    rows.append(back_row(t))
    text = "📘 <b>Fanlar</b>\n\n" + (", ".join(escape(s.name) for s in subjects) or "<i>Hali fan yo'q.</i>")
    await show(cb, text + "\n\n<i>O'chirish uchun fan nomini bosing.</i>", kb(rows))


@router.callback_query(F.data == "admin:subjects")
async def subjects(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    await subjects_screen(cb, session, t)


@router.callback_query(F.data == "admin:snew")
async def subject_new(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(NameForm.name)
    await state.update_data(kind="subject")
    await show(cb, "📘 Fan nomini yuboring (masalan: <code>Matematika</code>). Bir nechtasini vergul bilan yuborishingiz mumkin.\n(Bekor qilish: /cancel)")


@router.callback_query(F.data.regexp(r"^admin:sdel:\d+$"))
async def subject_del(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    sid = arg(cb.data, 2)
    if await _count(session, Homework, Homework.subject_id == sid) + await _count(session, Grade, Grade.subject_id == sid):
        await cb.answer("❌ Bu fan bo'yicha vazifa/baholar bor, o'chirib bo'lmaydi.", show_alert=True)
        return
    s = await session.get(Subject, sid)
    if s:
        await session.delete(s)
    await session.flush()
    await cb.answer("🗑 O'chirildi")
    await subjects_screen(cb, session, t)


@router.message(StateFilter(NameForm.name), F.text)
async def name_got(message: Message, state: FSMContext, session: AsyncSession, t: Translator) -> None:
    kind = (await state.get_data())["kind"]
    await state.clear()
    names = [n.strip()[:20 if kind == "class" else 100] for n in (message.text or "").split(",") if n.strip()]
    model = SchoolClass if kind == "class" else Subject
    existing = {n.lower() for n in (await session.scalars(select(model.name))).all()}
    added = []
    for n in names:
        if n.lower() not in existing:
            session.add(model(name=n))
            existing.add(n.lower())
            added.append(n)
    back = "admin:classes" if kind == "class" else "admin:subjects"
    await message.answer(
        f"✅ Qo'shildi: {escape(', '.join(added))}" if added else "ℹ️ Yangi nom qo'shilmadi (allaqachon mavjud).",
        reply_markup=kb([back_row(t, back)]),
    )


# ---------- dars jadvali ----------
async def notify_class(bot: Bot, session: AsyncSession, cid: int, text: str) -> None:
    await notify(bot, session, await audience(session, cid), text)


@router.callback_query(F.data == "admin:sch")
async def sch_menu(cb: CallbackQuery, session: AsyncSession, state: FSMContext, t: Translator) -> None:
    await state.clear()
    classes = await get_classes(session)
    rows = grid([b(c.name, f"admin:schc:{c.id}") for c in classes], 3)
    rows.append([b("📥 Excel'dan yuklash (hamma sinf)", "admin:schxl")])
    rows.append(back_row(t))
    head = "🗓 <b>Dars jadvali</b>\n\nSinfni tanlang yoki jadvalni Excel fayldan hamma sinf uchun birdan yuklang."
    if not classes:
        head += "\n\n<i>Hali sinf yo'q — Excel yuklasangiz, sinflar avtomatik yaratiladi.</i>"
    await show(cb, head, kb(rows))


@router.callback_query(F.data.regexp(r"^admin:schc:\d+$"))
async def sch_class(cb: CallbackQuery, session: AsyncSession, state: FSMContext, t: Translator) -> None:
    await state.clear()
    cid = arg(cb.data, 2)
    rows = grid([b(WEEKDAYS[i], f"admin:schd:{cid}:{i}") for i in range(6)], 3)
    rows += [
        [b("📆 Butun haftani bir xabarda kiritish", f"admin:schw:{cid}")],
        [b("⚠️ Kunlik o'zgarish", f"admin:schx:{cid}"), b("👁 Haftani ko'rish", f"sch:week:{cid}")],
        [b("📋 Kunni nusxalash", f"admin:schcp:{cid}"), b("📑 Boshqa sinfdan nusxa", f"admin:schcc:{cid}")],
        back_row(t, "admin:sch"),
    ]
    await show(cb, f"🗓 <b>{escape(await class_name(session, cid))}</b> · kunni tanlang yoki amalni bajaring", kb(rows))


@router.callback_query(F.data.regexp(r"^admin:schd:\d+:\d+$"))
async def sch_day(cb: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    cid, wd = arg(cb.data, 2), arg(cb.data, 3)
    row = await session.scalar(select(Schedule).where(Schedule.class_id == cid, Schedule.weekday == wd))
    await state.set_state(SchForm.text)
    await state.update_data(cid=cid, wd=wd)
    cur = f"\n\nHozirgi jadval:\n<code>{escape(row.text)}</code>" if row else ""
    await show(
        cb,
        f"✍️ <b>{WEEKDAYS[wd]}</b> uchun jadvalni yuboring, masalan:\n<code>1. Matematika 08:30\n2. Ona tili 09:25</code>"
        f"\n\nTozalash uchun <code>-</code> yuboring.{cur}\n(Bekor qilish: /cancel)",
    )


@router.message(StateFilter(SchForm.text), F.text)
async def sch_save(message: Message, state: FSMContext, session: AsyncSession, bot: Bot, t: Translator) -> None:
    data = await state.get_data()
    await state.clear()
    text = (message.text or "").strip()
    await set_day(session, data["cid"], data["wd"], None if text == "-" else text)
    if text != "-":
        await notify_class(bot, session, data["cid"], f"🗓 Dars jadvali yangilandi: {WEEKDAYS[data['wd']]}")
    await message.answer(
        "🗑 Jadval tozalandi." if text == "-" else "✅ Jadval saqlandi, sinfga xabar yuborildi.",
        reply_markup=kb([[b("🗓 Yana", f"admin:schc:{data['cid']}")], back_row(t)]),
    )


# --- butun hafta ---
@router.callback_query(F.data.regexp(r"^admin:schw:\d+$"))
async def sch_week_start(cb: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    cid = arg(cb.data, 2)
    await state.set_state(SchForm.week)
    await state.update_data(cid=cid)
    await show(cb, f"📆 <b>{escape(await class_name(session, cid))}</b>\n\n{WEEK_HELP}\n\n(Bekor qilish: /cancel)")


@router.message(StateFilter(SchForm.week), F.text)
async def sch_week_save(message: Message, state: FSMContext, session: AsyncSession, bot: Bot, t: Translator) -> None:
    try:
        parsed = parse_week(message.text or "")
    except ValueError as exc:
        await message.answer(f"⚠️ {escape(str(exc))}\n\nQayta yuboring yoki /cancel.")
        return
    data = await state.get_data()
    await state.clear()
    await set_week(session, data["cid"], parsed)
    days = ", ".join(WEEKDAYS[i] for i in sorted(parsed) if i <= 5)
    await notify_class(bot, session, data["cid"], "🗓 Dars jadvali yangilandi")
    await message.answer(
        f"✅ Saqlandi: {days}. Sinfga xabar yuborildi.",
        reply_markup=kb([[b("👁 Haftani ko'rish", f"sch:week:{data['cid']}")], back_row(t, f"admin:schc:{data['cid']}")]),
    )


# --- nusxalash ---
@router.callback_query(F.data.regexp(r"^admin:schcp:\d+$"))
async def sch_copy_src(cb: CallbackQuery, t: Translator) -> None:
    cid = arg(cb.data, 2)
    rows = grid([b(WEEKDAYS[i], f"admin:schcp1:{cid}:{i}") for i in range(6)], 3)
    rows.append(back_row(t, f"admin:schc:{cid}"))
    await show(cb, "📋 Qaysi kun jadvalidan nusxa olinadi?", kb(rows))


@router.callback_query(F.data.regexp(r"^admin:schcp1:\d+:\d+$"))
async def sch_copy_dst(cb: CallbackQuery, t: Translator) -> None:
    cid, src = arg(cb.data, 2), arg(cb.data, 3)
    rows = grid([b(WEEKDAYS[i], f"admin:schcp2:{cid}:{src}:{i}") for i in range(6) if i != src], 3)
    rows.append([b("📑 Qolgan hamma kunlarga", f"admin:schcp2:{cid}:{src}:9")])
    rows.append(back_row(t, f"admin:schcp:{cid}"))
    await show(cb, f"📋 <b>{WEEKDAYS[src]}</b> jadvali qaysi kun(lar)ga nusxalansin?", kb(rows))


@router.callback_query(F.data.regexp(r"^admin:schcp2:\d+:\d+:\d+$"))
async def sch_copy_do(cb: CallbackQuery, session: AsyncSession, bot: Bot, t: Translator) -> None:
    cid, src, dst = arg(cb.data, 2), arg(cb.data, 3), arg(cb.data, 4)
    targets = [i for i in range(6) if i != src] if dst == 9 else [dst]
    if not await copy_day(session, cid, src, targets):
        await cb.answer(f"❌ {WEEKDAYS[src]} uchun jadval kiritilmagan", show_alert=True)
        return
    await notify_class(bot, session, cid, "🗓 Dars jadvali yangilandi")
    await cb.answer("✅ Nusxalandi")
    await sch_class_by_id(cb, session, t, cid)


async def sch_class_by_id(cb: CallbackQuery, session: AsyncSession, t: Translator, cid: int) -> None:
    rows = grid([b(WEEKDAYS[i], f"admin:schd:{cid}:{i}") for i in range(6)], 3)
    rows += [[b("👁 Haftani ko'rish", f"sch:week:{cid}")], back_row(t, f"admin:schc:{cid}")]
    await show(cb, f"✅ <b>{escape(await class_name(session, cid))}</b> jadvali yangilandi.", kb(rows))


@router.callback_query(F.data.regexp(r"^admin:schcc:\d+$"))
async def sch_copy_class(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    cid = arg(cb.data, 2)
    others = [c for c in await get_classes(session) if c.id != cid]
    if not others:
        await cb.answer("Boshqa sinf yo'q", show_alert=True)
        return
    rows = grid([b(c.name, f"admin:schcc2:{cid}:{c.id}") for c in others], 3)
    rows.append(back_row(t, f"admin:schc:{cid}"))
    await show(cb, f"📑 Qaysi sinf jadvalidan <b>{escape(await class_name(session, cid))}</b> ga nusxa olinsin?\n"
                   "<i>Mavjud jadval ustiga yoziladi.</i>", kb(rows))


@router.callback_query(F.data.regexp(r"^admin:schcc2:\d+:\d+$"))
async def sch_copy_class_do(cb: CallbackQuery, session: AsyncSession, bot: Bot, t: Translator) -> None:
    dst, src = arg(cb.data, 2), arg(cb.data, 3)
    n = await copy_class(session, src, dst)
    if not n:
        await cb.answer("❌ Bu sinfda jadval yo'q", show_alert=True)
        return
    await notify_class(bot, session, dst, "🗓 Dars jadvali yangilandi")
    await cb.answer(f"✅ {n} kun nusxalandi")
    await sch_class_by_id(cb, session, t, dst)


# --- kunlik o'zgarish (faqat bitta sana uchun) ---
@router.callback_query(F.data.regexp(r"^admin:schx:\d+$"))
async def sch_change_date(cb: CallbackQuery, t: Translator) -> None:
    cid = arg(cb.data, 2)
    days = [today() + timedelta(days=i) for i in range(7)]
    rows = grid([b(f"{WEEKDAYS_SHORT[d.weekday()] if d.weekday() < 6 else 'Ya'} {d:%d.%m}", f"admin:schx2:{cid}:{i}")
                 for i, d in enumerate(days)], 4)
    rows.append(back_row(t, f"admin:schc:{cid}"))
    await show(cb, "⚠️ <b>Kunlik o'zgarish</b>\n\nQaysi sana uchun? (faqat shu kunga ko'rinadi, doimiy jadval o'zgarmaydi)", kb(rows))


@router.callback_query(F.data.regexp(r"^admin:schx2:\d+:\d+$"))
async def sch_change_text(cb: CallbackQuery, state: FSMContext) -> None:
    cid, off = arg(cb.data, 2), arg(cb.data, 3)
    day = today() + timedelta(days=off)
    await state.set_state(SchForm.change)
    await state.update_data(cid=cid, day=day.isoformat())
    await show(cb, f"⚠️ <b>{day:%d.%m.%Y}</b> uchun o'zgarish matnini yuboring (masalan: «1-dars bekor, 2-dars Fizika»).\n"
                   "O'chirish uchun <code>-</code>.\n(Bekor qilish: /cancel)")


@router.message(StateFilter(SchForm.change), F.text)
async def sch_change_save(message: Message, state: FSMContext, session: AsyncSession, bot: Bot, t: Translator) -> None:
    data = await state.get_data()
    await state.clear()
    day = date.fromisoformat(data["day"])
    text = (message.text or "").strip()
    row = await session.scalar(select(ScheduleChange).where(ScheduleChange.class_id == data["cid"], ScheduleChange.day == day))
    if text == "-":
        if row:
            await session.delete(row)
        msg = "🗑 O'zgarish o'chirildi."
    else:
        if row:
            row.text = text[:1000]
        else:
            session.add(ScheduleChange(class_id=data["cid"], day=day, text=text[:1000]))
        await notify_class(bot, session, data["cid"], f"⚠️ {day:%d.%m}: dars jadvalida o'zgarish — {text[:300]}")
        msg = "✅ O'zgarish saqlandi, sinfga xabar yuborildi."
    await message.answer(msg, reply_markup=kb([back_row(t, f"admin:schc:{data['cid']}")]))


# ---------- foydalanuvchilar ----------
@router.callback_query(F.data == "admin:users")
async def users_menu(cb: CallbackQuery, state: FSMContext, t: Translator) -> None:
    await state.clear()
    rows = [
        [b("👨‍🎓 O'quvchilar", "admin:ul:student"), b("👩‍🏫 O'qituvchilar", "admin:ul:teacher")],
        [b("👨‍👩‍👧 Ota-onalar", "admin:ul:parent"), b("🔎 Qidirish", "admin:usearch")],
        back_row(t),
    ]
    await show(cb, "👥 <b>Foydalanuvchilar</b>\n\nRo'yxatni tanlang yoki ism / @username / Telegram ID bo'yicha qidiring.", kb(rows))


def _users_kb(users: list[User], t: Translator) -> list[list]:
    rows = [[b(f"{u.full_name[:28]} · {ROLE_NAMES.get(u.role, '-')}", f"admin:u:{u.id}")] for u in users]
    rows.append(back_row(t, "admin:users"))
    return rows


@router.callback_query(F.data.regexp(r"^admin:ul:(student|teacher|parent)$"))
async def users_list(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    role = (cb.data or "").split(":")[2]
    users = (await session.scalars(select(User).where(User.role == role).order_by(User.id.desc()).limit(20))).all()
    await show(cb, f"👥 <b>{ROLE_NAMES[role]}lar</b> (oxirgi 20 ta)" + ("" if users else "\n\n<i>Yo'q.</i>"), kb(_users_kb(list(users), t)))


@router.callback_query(F.data == "admin:usearch")
async def usearch(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(UserSearch.query)
    await show(cb, "🔎 Ism, @username yoki Telegram ID yuboring.\n(Bekor qilish: /cancel)")


@router.message(StateFilter(UserSearch.query), F.text)
async def usearch_do(message: Message, state: FSMContext, session: AsyncSession, t: Translator) -> None:
    await state.clear()
    q = (message.text or "").strip().lstrip("@")[:50]
    conds = [User.full_name.ilike(f"%{q}%"), User.username.ilike(f"%{q}%")]
    if q.isdigit():
        conds.append(User.telegram_id == int(q))
    users = (await session.scalars(select(User).where(or_(*conds)).limit(15))).all()
    await message.answer("🔎 <b>Natijalar</b>" + ("" if users else "\n\n<i>Topilmadi.</i>"), reply_markup=kb(_users_kb(list(users), t)))


async def user_card(cb: CallbackQuery, session: AsyncSession, t: Translator, uid: int) -> None:
    u = await session.get(User, uid)
    if u is None:
        await cb.answer("❌ Topilmadi", show_alert=True)
        return
    text = (
        f"👤 <b>{escape(u.full_name)}</b>\n"
        f"🆔 <code>{u.telegram_id}</code>" + (f" · @{escape(u.username)}" if u.username else "") + "\n"
        f"🎭 Rol: {ROLE_NAMES.get(u.role, '-')}"
        + (" · ✅ tasdiqlangan" if u.role == Role.TEACHER.value and u.is_verified else "")
        + f"\n🏫 Sinf: {escape(await class_name(session, u.class_id))}\n"
        f"📍 Holat: {'🟢 faol' if u.is_active else '🔴 bloklangan'}"
    )
    rows = [
        [b("👨‍🎓", f"admin:ur:{uid}:student"), b("👩‍🏫", f"admin:ur:{uid}:teacher"), b("👨‍👩‍👧", f"admin:ur:{uid}:parent")],
        [b("✅ Tasdiqlash/Bekor", f"admin:uv:{uid}"), b("🏫 Sinf", f"admin:uc:{uid}")],
        [b("🔒 Bloklash" if u.is_active else "🔓 Faollashtirish", f"admin:ua:{uid}")],
        [b("🔑 Kabinet parolini tiklash", f"admin:ucr:{uid}")],
        back_row(t, "admin:users"),
    ]
    await show(cb, text, kb(rows))


@router.callback_query(F.data.regexp(r"^admin:u:\d+$"))
async def user_view(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    await user_card(cb, session, t, arg(cb.data, 2))


@router.callback_query(F.data.regexp(r"^admin:ur:\d+:(student|teacher|parent)$"))
async def user_role(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    uid, role = arg(cb.data, 2), (cb.data or "").split(":")[3]
    u = await session.get(User, uid)
    if u and u.telegram_id not in settings.admin_ids:
        u.role = role
        session.add(AuditLog(actor_telegram_id=cb.from_user.id, action="user.role", details=f"{u.telegram_id}:{role}"))
        await session.flush()
    await user_card(cb, session, t, uid)


@router.callback_query(F.data.regexp(r"^admin:uv:\d+$"))
async def user_verify(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    uid = arg(cb.data, 2)
    u = await session.get(User, uid)
    if u:
        u.is_verified = not u.is_verified
        await session.flush()
    await user_card(cb, session, t, uid)


@router.callback_query(F.data.regexp(r"^admin:ua:\d+$"))
async def user_active(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    uid = arg(cb.data, 2)
    u = await session.get(User, uid)
    if u and u.telegram_id not in settings.admin_ids:
        u.is_active = not u.is_active
        session.add(AuditLog(actor_telegram_id=cb.from_user.id, action="user.active", details=f"{u.telegram_id}:{u.is_active}"))
        await session.flush()
    await user_card(cb, session, t, uid)


@router.callback_query(F.data.regexp(r"^admin:ucr:\d+$"))
async def user_cabinet_reset(cb: CallbackQuery, session: AsyncSession, bot: Bot, t: Translator) -> None:
    uid = arg(cb.data, 2)
    u = await session.get(User, uid)
    if u and u.cabinet_login:
        reset_credentials(u)
        session.add(AuditLog(actor_telegram_id=cb.from_user.id, action="cabinet.reset", details=str(u.telegram_id)))
        try:
            await bot.send_message(u.telegram_id, "🔑 Kabinet parolingiz administrator tomonidan tiklandi. Kabinetni qayta yarating.")
        except Exception:
            pass
        await cb.answer("✅ Tiklandi. Foydalanuvchi qayta yaratadi.", show_alert=True)
    else:
        await cb.answer("Bu foydalanuvchida kabinet yaratilmagan.", show_alert=True)
    await user_card(cb, session, t, uid)


@router.callback_query(F.data.regexp(r"^admin:uc:\d+$"))
async def user_class_pick(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    uid = arg(cb.data, 2)
    classes = await get_classes(session)
    rows = grid([b(c.name, f"admin:ucs:{uid}:{c.id}") for c in classes], 3)
    rows.append([b("❌ Sinfsiz", f"admin:ucs:{uid}:0")])
    rows.append(back_row(t, f"admin:u:{uid}"))
    await show(cb, "🏫 <b>Sinfni tanlang</b>", kb(rows))


@router.callback_query(F.data.regexp(r"^admin:ucs:\d+:\d+$"))
async def user_class_set(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    uid, cid = arg(cb.data, 2), arg(cb.data, 3)
    u = await session.get(User, uid)
    if u:
        u.class_id = cid or None
        await session.flush()
    await user_card(cb, session, t, uid)
