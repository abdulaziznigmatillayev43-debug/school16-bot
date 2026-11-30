import csv
import io
from html import escape

from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.filters.admin import IsAdmin
from src.handlers.common import class_chooser
from src.handlers.events import events_screen
from src.handlers.news import start_broadcast
from src.handlers.polls import poll_results, poll_screen
from src.models import Announcement, Event, LibraryItem, NewsReaction, Olympiad, OlympiadReg, Poll, PollVote, User
from src.services.school import audience
from src.states.forms import EventForm, NewsEdit, NewsForm, OlForm, PollForm, PostTime
from src.utils.common import arg, b, back_row, fmt_date, fmt_local, kb, notify, parse_date, parse_local_dt, utcnow
from src.utils.i18n import Translator
from src.utils.ui import show

router = Router(name="admin_content")
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())


# ---------- yangiliklar ----------
@router.callback_query(F.data == "admin:news")
async def news_menu(cb: CallbackQuery, t: Translator) -> None:
    rows = [
        [b("➕ Yangilik yaratish", "admin:news_new")],
        [b("📋 Ro'yxat / tahrirlash", "news:list"), b("⏰ Rejalashtirilganlar", "admin:news_pending")],
        back_row(t),
    ]
    await show(
        cb,
        "📢 <b>Yangiliklar</b>\n\nYaratish, tahrirlash, o'chirish va belgilangan vaqtga rejalashtirish mumkin.\n"
        "Tezkor buyruqlar: /yangilik, /rejalash, /xabar (/help_admin).",
        kb(rows),
    )


@router.callback_query(F.data == "admin:news_pending")
async def news_pending(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    items = (await session.scalars(
        select(Announcement).where(Announcement.publish_at.is_not(None), Announcement.pushed_at.is_(None))
        .order_by(Announcement.publish_at).limit(15)
    )).all()
    rows = [[b(f"⏰ {fmt_local(a.publish_at)} · {a.title[:30]}", f"news:v:{a.id}")] for a in items]
    rows.append(back_row(t, "admin:news"))
    await show(cb, "⏰ <b>Rejalashtirilgan e'lonlar</b>" + ("" if items else "\n\n<i>Yo'q.</i>"), kb(rows))


@router.callback_query(F.data.regexp(r"^admin:news_when:\d+$"))
async def news_when(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(PostTime.when)
    await state.update_data(aid=arg(cb.data, 2))
    await show(
        cb,
        "⏰ Qachon yuborilsin? <code>DD.MM.YYYY HH:MM</code> (Toshkent vaqti), masalan <code>25.12.2026 09:00</code>\n"
        "Rejani bekor qilish uchun <code>-</code>.\n(Bekor qilish: /cancel)",
    )


@router.message(StateFilter(PostTime.when), F.text)
async def news_when_save(message: Message, state: FSMContext, session: AsyncSession, t: Translator) -> None:
    data = await state.get_data()
    a = await session.get(Announcement, data["aid"])
    text = (message.text or "").strip()
    if a is None:
        await state.clear()
        await message.answer("❌ Topilmadi.")
        return
    if text == "-":
        a.publish_at = None
        msg = "✅ Reja bekor qilindi (yangilik saqlangan holda qoldi)."
    else:
        try:
            when = parse_local_dt(text)
        except ValueError:
            await message.answer("⚠️ Format noto'g'ri. Masalan: 25.12.2026 09:00")
            return
        if when <= utcnow():
            await message.answer("⚠️ Vaqt o'tib ketgan. Kelajakdagi vaqtni kiriting.")
            return
        a.publish_at, a.pushed_at = when, None
        msg = f"✅ Yangilik <b>{fmt_local(when)}</b> da avtomatik yuboriladi."
    await state.clear()
    await message.answer(msg, reply_markup=kb([[b("👁 Ko'rish", f"news:v:{a.id}")], back_row(t, "admin:news")]))


@router.callback_query(F.data.regexp(r"^admin:news_edit:\d+$"))
async def news_edit(cb: CallbackQuery, state: FSMContext, t: Translator) -> None:
    await state.clear()
    aid = arg(cb.data, 2)
    rows = [
        [b("✏️ Sarlavha", f"admin:news_ef:{aid}:title"), b("✏️ Matn", f"admin:news_ef:{aid}:body")],
        [b("🖼 Rasm/video/hujjat", f"admin:news_ef:{aid}:media")],
        [b("⏰ Vaqt", f"admin:news_when:{aid}")],
        back_row(t, f"news:v:{aid}"),
    ]
    await show(cb, "✏️ <b>Nimani o'zgartiramiz?</b>", kb(rows))


@router.callback_query(F.data.regexp(r"^admin:news_ef:\d+:(title|body|media)$"))
async def news_edit_field(cb: CallbackQuery, state: FSMContext) -> None:
    aid, field = arg(cb.data, 2), (cb.data or "").split(":")[3]
    await state.set_state(NewsEdit.value)
    await state.update_data(aid=aid, field=field)
    hint = {
        "title": "Yangi sarlavhani yuboring (maks. 100 belgi).",
        "body": "Yangi matnni yuboring (maks. 800 belgi).",
        "media": "Yangi rasm, video yoki hujjatni yuboring. Mavjudini olib tashlash uchun <code>-</code>.",
    }[field]
    await show(cb, f"✏️ {hint}\n(Bekor qilish: /cancel)")


@router.message(StateFilter(NewsEdit.value), F.text | F.photo | F.video | F.document)
async def news_edit_save(message: Message, state: FSMContext, session: AsyncSession, t: Translator) -> None:
    data = await state.get_data()
    a = await session.get(Announcement, data["aid"])
    if a is None:
        await state.clear()
        await message.answer("❌ Topilmadi.")
        return
    field = data["field"]
    if field == "media":
        if message.photo:
            a.media_type, a.media_file_id = "photo", message.photo[-1].file_id
        elif message.video:
            a.media_type, a.media_file_id = "video", message.video.file_id
        elif message.document:
            a.media_type, a.media_file_id = "document", message.document.file_id
        elif (message.text or "").strip() == "-":
            a.media_type, a.media_file_id = None, None
        else:
            await message.answer("⚠️ Rasm, video yoki hujjat yuboring (yoki olib tashlash uchun -).")
            return
    else:
        value = (message.text or "").strip()
        limit = 100 if field == "title" else 800
        if not value or len(value) > limit:
            await message.answer(f"⚠️ Matn bo'sh bo'lmasin va {limit} belgidan oshmasin.")
            return
        setattr(a, field, value)
    await state.clear()
    await message.answer("✅ Yangilandi.", reply_markup=kb([[b("👁 Ko'rish", f"news:v:{a.id}")], back_row(t, "admin:news")]))


@router.callback_query(F.data == "admin:news_new")
async def news_new(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    await class_chooser(cb, session, t, "admin:news_to", "🎯 <b>Kimga yuboriladi?</b> Sinfni tanlang yoki «Hammaga».")


@router.callback_query(F.data == "admin:news_to:all")
async def news_to_all(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(NewsForm.title)
    await state.update_data(class_id=None, by_admin=True)
    await show(cb, "📝 Sarlavhani yuboring (maks. 100 belgi).\n(Bekor qilish: /cancel)")


@router.callback_query(F.data.regexp(r"^admin:news_to:\d+$"))
async def news_to_class(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(NewsForm.title)
    await state.update_data(class_id=arg(cb.data, 2), by_admin=True)
    await show(cb, "📝 Sarlavhani yuboring (maks. 100 belgi).\n(Bekor qilish: /cancel)")


@router.callback_query(F.data.regexp(r"^admin:news_push:\d+$"))
async def news_push(cb: CallbackQuery, session: AsyncSession, bot: Bot) -> None:
    a = await session.get(Announcement, arg(cb.data, 2))
    if a is None:
        await cb.answer("❌ Topilmadi", show_alert=True)
        return
    ids = [u.telegram_id for u in await audience(session, a.class_id) if u.telegram_id != cb.from_user.id]
    start_broadcast(bot, ids, a)
    await cb.answer(f"📣 {len(ids)} ta foydalanuvchiga yuborilmoqda", show_alert=True)


@router.callback_query(F.data.regexp(r"^admin:news_del:\d+$"))
async def news_del(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    aid = arg(cb.data, 2)
    await session.execute(delete(NewsReaction).where(NewsReaction.announcement_id == aid))
    a = await session.get(Announcement, aid)
    if a:
        await session.delete(a)
    await session.flush()
    await cb.answer("🗑 O'chirildi")
    await show(cb, "🗑 Yangilik o'chirildi.", kb([back_row(t, "news:list")]))


# ---------- tadbirlar ----------
@router.callback_query(F.data == "admin:events")
async def events_menu(cb: CallbackQuery, t: Translator) -> None:
    rows = [
        [b("➕ Tadbir", "admin:ev_new:event"), b("➕ Yig'ilish", "admin:ev_new:meeting")],
        [b("📋 Tadbirlar", "ev:list:event"), b("📋 Yig'ilishlar", "ev:list:meeting")],
        back_row(t),
    ]
    await show(cb, "📅 <b>Tadbirlar va yig'ilishlar</b>", kb(rows))


@router.callback_query(F.data.regexp(r"^admin:ev_new:(event|meeting)$"))
async def ev_new(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(EventForm.title)
    await state.update_data(kind=(cb.data or "").split(":")[2])
    await show(cb, "📝 Sarlavhani yuboring.\n(Bekor qilish: /cancel)")


@router.message(StateFilter(EventForm.title), F.text)
async def ev_title(message: Message, state: FSMContext) -> None:
    await state.update_data(title=(message.text or "").strip()[:150])
    await state.set_state(EventForm.body)
    await message.answer("✍️ Tavsifni yuboring (joy, vaqt, tafsilotlar).")


@router.message(StateFilter(EventForm.body), F.text)
async def ev_body(message: Message, state: FSMContext) -> None:
    await state.update_data(body=(message.text or "").strip()[:1000])
    await state.set_state(EventForm.date)
    await message.answer("🗓 Sana: <code>DD.MM.YYYY</code> yoki <code>-</code>")


@router.message(StateFilter(EventForm.date), F.text)
async def ev_date(message: Message, state: FSMContext, session: AsyncSession, bot: Bot, t: Translator) -> None:
    try:
        d = parse_date(message.text or "")
    except ValueError:
        await message.answer("⚠️ Format noto'g'ri. Masalan: 05.12.2026 yoki -")
        return
    data = await state.get_data()
    await state.clear()
    session.add(Event(title=data["title"], body=data["body"], event_date=d, kind=data["kind"]))
    label = "Tadbir" if data["kind"] == "event" else "Yig'ilish"
    await notify(bot, session, await audience(session), f"📅 {label}: {data['title']} · {fmt_date(d)}")
    await message.answer("✅ Saqlandi va foydalanuvchilarga xabar yuborildi.", reply_markup=kb([back_row(t, "admin:events")]))


@router.callback_query(F.data.regexp(r"^admin:ev_del:\d+:(event|meeting)$"))
async def ev_del(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    e = await session.get(Event, arg(cb.data, 2))
    if e:
        await session.delete(e)
        await session.flush()
    await cb.answer("🗑 O'chirildi")
    await events_screen(cb, session, user, t, (cb.data or "").split(":")[3])


# ---------- olimpiadalar ----------
@router.callback_query(F.data == "admin:ol_new")
async def ol_new(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(OlForm.title)
    await show(cb, "🎓 Olimpiada nomini yuboring.\n(Bekor qilish: /cancel)")


@router.message(StateFilter(OlForm.title), F.text)
async def ol_title(message: Message, state: FSMContext) -> None:
    await state.update_data(title=(message.text or "").strip()[:150])
    await state.set_state(OlForm.desc)
    await message.answer("✍️ Tavsif (fan, shartlar, ro'yxatdan o'tish muddati):")


@router.message(StateFilter(OlForm.desc), F.text)
async def ol_desc(message: Message, state: FSMContext) -> None:
    await state.update_data(desc=(message.text or "").strip()[:1000])
    await state.set_state(OlForm.date)
    await message.answer("🗓 O'tkazilish sanasi: <code>DD.MM.YYYY</code> yoki <code>-</code>")


@router.message(StateFilter(OlForm.date), F.text)
async def ol_date(message: Message, state: FSMContext, session: AsyncSession, bot: Bot, t: Translator) -> None:
    try:
        d = parse_date(message.text or "")
    except ValueError:
        await message.answer("⚠️ Format noto'g'ri. Masalan: 05.12.2026 yoki -")
        return
    data = await state.get_data()
    await state.clear()
    session.add(Olympiad(title=data["title"], description=data["desc"], event_date=d))
    await notify(bot, session, await audience(session), f"🎓 Yangi olimpiada: {data['title']}")
    await message.answer("✅ Olimpiada qo'shildi.", reply_markup=kb([back_row(t, "ol:list")]))


@router.callback_query(F.data.regexp(r"^admin:ol_res:\d+$"))
async def ol_res(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(OlForm.result)
    await state.update_data(oid=arg(cb.data, 2))
    await show(cb, "🏁 Natijalar matnini yuboring (g'oliblar, o'rinlar...).\n(Bekor qilish: /cancel)")


@router.message(StateFilter(OlForm.result), F.text)
async def ol_res_save(message: Message, state: FSMContext, session: AsyncSession, bot: Bot, t: Translator) -> None:
    data = await state.get_data()
    await state.clear()
    o = await session.get(Olympiad, data["oid"])
    if o is None:
        await message.answer("❌ Topilmadi.")
        return
    o.result_text = (message.text or "").strip()[:3000]
    users = (await session.scalars(select(User).join(OlympiadReg, OlympiadReg.user_id == User.id).where(OlympiadReg.olympiad_id == o.id))).all()
    await notify(bot, session, list(users), f"🏁 «{o.title}» olimpiadasi natijalari e'lon qilindi")
    await message.answer("✅ Natijalar saqlandi, ishtirokchilarga xabar yuborildi.", reply_markup=kb([back_row(t, f"ol:v:{o.id}")]))


@router.callback_query(F.data.regexp(r"^admin:ol_regs:\d+$"))
async def ol_regs(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    oid = arg(cb.data, 2)
    rows_db = (await session.execute(
        select(OlympiadReg, User).join(User, User.id == OlympiadReg.user_id).where(OlympiadReg.olympiad_id == oid)
    )).all()
    lines = [f"{i + 1}. {escape(u.full_name)}" + (" 📜" if r.cert_file_id else "") for i, (r, u) in enumerate(rows_db)]
    rows = [[b(f"📜 {u.full_name[:30]}", f"admin:ol_cert:{r.id}")] for r, u in rows_db if r.cert_file_id]
    rows.append(back_row(t, f"ol:v:{oid}"))
    await show(cb, "👥 <b>Ishtirokchilar</b>\n\n" + ("\n".join(lines) or "<i>Hali yo'q.</i>"), kb(rows))


@router.callback_query(F.data.regexp(r"^admin:ol_cert:\d+$"))
async def ol_cert(cb: CallbackQuery, session: AsyncSession) -> None:
    reg = await session.get(OlympiadReg, arg(cb.data, 2))
    if reg is None or not reg.cert_file_id or not isinstance(cb.message, Message):
        await cb.answer("❌ Topilmadi", show_alert=True)
        return
    send = cb.message.answer_photo if reg.cert_type == "photo" else cb.message.answer_document
    await send(reg.cert_file_id)
    await cb.answer()


@router.callback_query(F.data.regexp(r"^admin:ol_del:\d+$"))
async def ol_del(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    oid = arg(cb.data, 2)
    await session.execute(delete(OlympiadReg).where(OlympiadReg.olympiad_id == oid))
    o = await session.get(Olympiad, oid)
    if o:
        await session.delete(o)
    await session.flush()
    await cb.answer("🗑 O'chirildi")
    await show(cb, "🗑 Olimpiada o'chirildi.", kb([back_row(t, "ol:list")]))


# ---------- so'rovnomalar ----------
@router.callback_query(F.data == "admin:poll_new")
async def poll_new(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(PollForm.question)
    await show(cb, "🗳 So'rovnoma savolini yuboring.\n(Bekor qilish: /cancel)")


@router.message(StateFilter(PollForm.question), F.text)
async def poll_q(message: Message, state: FSMContext) -> None:
    await state.update_data(q=(message.text or "").strip()[:300])
    await state.set_state(PollForm.options)
    await message.answer("📋 Variantlarni yuboring — <b>har birini yangi qatordan</b> (2 tadan 8 tagacha).")


@router.message(StateFilter(PollForm.options), F.text)
async def poll_opts(message: Message, state: FSMContext, session: AsyncSession, bot: Bot, t: Translator) -> None:
    opts = [o.strip()[:60] for o in (message.text or "").splitlines() if o.strip()]
    if not 2 <= len(opts) <= 8:
        await message.answer("⚠️ Variantlar soni 2 dan 8 gacha bo'lishi kerak.")
        return
    data = await state.get_data()
    await state.clear()
    session.add(Poll(question=data["q"], options="\n".join(opts)))
    await notify(bot, session, await audience(session), f"🗳 Yangi so'rovnoma: {data['q']}")
    await message.answer("✅ So'rovnoma yaratildi va hammaga xabar yuborildi.", reply_markup=kb([back_row(t, "poll:list")]))


@router.callback_query(F.data.regexp(r"^admin:poll_close:\d+$"))
async def poll_close(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    p = await session.get(Poll, arg(cb.data, 2))
    if p:
        p.is_open = False
        await session.flush()
    await poll_screen(cb, session, user, t, arg(cb.data, 2), "🔒 So'rovnoma yopildi")


@router.callback_query(F.data.regexp(r"^admin:poll_del:\d+$"))
async def poll_del(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    pid = arg(cb.data, 2)
    await session.execute(delete(PollVote).where(PollVote.poll_id == pid))
    p = await session.get(Poll, pid)
    if p:
        await session.delete(p)
    await session.flush()
    await cb.answer("🗑 O'chirildi")
    await show(cb, "🗑 So'rovnoma o'chirildi.", kb([back_row(t, "poll:list")]))


@router.callback_query(F.data.regexp(r"^admin:poll_export:\d+$"))
async def poll_export(cb: CallbackQuery, session: AsyncSession) -> None:
    p = await session.get(Poll, arg(cb.data, 2))
    if p is None or not isinstance(cb.message, Message):
        await cb.answer("❌ Topilmadi", show_alert=True)
        return
    options, counts = await poll_results(session, p)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Savol", p.question])
    w.writerow(["Variant", "Ovozlar"])
    w.writerows(zip(options, counts, strict=True))
    data = buf.getvalue().encode("utf-8-sig")  # Excel uchun BOM
    await cb.message.answer_document(BufferedInputFile(data, f"poll_{p.id}.csv"), caption="📥 Natijalar (anonim)")
    await cb.answer()


# ---------- kutubxona ----------
@router.callback_query(F.data.regexp(r"^admin:lib_del:\d+$"))
async def lib_del(cb: CallbackQuery, session: AsyncSession) -> None:
    item = await session.get(LibraryItem, arg(cb.data, 2))
    if item:
        await session.delete(item)
        await session.flush()
    await cb.answer("🗑 O'chirildi", show_alert=True)
