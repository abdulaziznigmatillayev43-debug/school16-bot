import asyncio
from html import escape
from urllib.parse import quote

from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.handlers.common import class_chooser, require_staff
from src.models import Announcement, AuditLog, NewsReaction, User
from src.services.school import audience, user_class_ids
from src.states.forms import NewsForm
from src.utils.common import arg, aware, b, back_row, fmt_local, is_admin_id, is_staff, kb, utcnow
from src.utils.i18n import Translator
from src.utils.ui import show

router = Router(name="news")
_tasks: set[asyncio.Task] = set()


def news_text(a: Announcement) -> str:
    return f"📰 <b>{escape(a.title)}</b>\n\n{escape(a.body)}\n\n<i>{a.created_at:%d.%m.%Y}</i>"


async def send_news(bot: Bot, tg_ids: list[int], text: str, media_type: str | None, file_id: str | None) -> int:
    sent = 0
    for tid in tg_ids:
        try:
            if media_type == "photo" and file_id:
                await bot.send_photo(tid, file_id, caption=text[:1024])
            elif media_type == "video" and file_id:
                await bot.send_video(tid, file_id, caption=text[:1024])
            elif media_type == "document" and file_id:
                await bot.send_document(tid, file_id, caption=text[:1024])
            else:
                await bot.send_message(tid, text)
            sent += 1
        except Exception:  # foydalanuvchi botni bloklagan bo'lishi mumkin
            pass
        await asyncio.sleep(0.05)  # Telegram limitiga hurmat
    return sent


def start_broadcast(bot: Bot, tg_ids: list[int], a: Announcement) -> None:
    task = asyncio.create_task(send_news(bot, tg_ids, news_text(a), a.media_type, a.media_file_id))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def list_screen(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    q = select(Announcement).order_by(Announcement.id.desc()).limit(8)
    now = utcnow()
    if not is_admin_id(user):  # rejalashtirilgan (hali vaqti kelmagan) e'lonlarni faqat admin ko'radi
        q = q.where(or_(Announcement.publish_at.is_(None), Announcement.publish_at <= now))
    if not is_staff(user):
        cids = await user_class_ids(session, user)
        q = q.where(or_(Announcement.class_id.is_(None), Announcement.class_id.in_(cids or [-1])))
    items = (await session.scalars(q)).all()

    def mark(a: Announcement) -> str:
        return "⏰ " if a.publish_at and a.pushed_at is None and aware(a.publish_at) > now else "📰 "

    rows = [[b(mark(a) + a.title[:45], f"news:v:{a.id}")] for a in items]
    rows.append([b("🔖 Saqlanganlar", "news:saved")])
    if is_admin_id(user):
        rows.append([b("➕ Yangilik yaratish", "admin:news_new")])
    rows.append(back_row(t))
    head = t("news_title") + "\n\n" + ("Yangilikni tanlang 👇" if items else t("news_empty"))
    await show(cb, head, kb(rows))


@router.callback_query(F.data == "news:list")
async def news_list(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    await list_screen(cb, session, user, t)


@router.callback_query(F.data == "news:saved")
async def saved(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    q = (
        select(Announcement)
        .join(NewsReaction, NewsReaction.announcement_id == Announcement.id)
        .where(NewsReaction.user_id == user.id, NewsReaction.kind == "save")
        .order_by(Announcement.id.desc())
        .limit(10)
    )
    items = (await session.scalars(q)).all()
    rows = [[b("🔖 " + a.title[:45], f"news:v:{a.id}")] for a in items]
    rows.append(back_row(t, "news:list"))
    await show(cb, "🔖 <b>Saqlangan yangiliklar</b>" + ("" if items else "\n\n<i>Hozircha yo'q.</i>"), kb(rows))


async def item_keyboard(session: AsyncSession, a: Announcement, user: User, bot: Bot, t: Translator) -> InlineKeyboardMarkup:
    async def has(kind: str) -> bool:
        return bool(await session.scalar(select(NewsReaction.id).where(
            NewsReaction.announcement_id == a.id, NewsReaction.user_id == user.id, NewsReaction.kind == kind)))

    likes = await session.scalar(
        select(func.count()).select_from(NewsReaction).where(NewsReaction.announcement_id == a.id, NewsReaction.kind == "like")
    ) or 0
    try:
        username = (await bot.me()).username or ""
    except Exception:
        username = ""
    link = f"https://t.me/{username}" if username else "https://t.me"
    share = InlineKeyboardButton(text="📤 Ulashish", url=f"https://t.me/share/url?url={quote(link)}&text={quote(a.title)}")
    rows = [
        [b(("❤️" if await has("like") else "🤍") + f" {likes}", f"news:r:{a.id}:like"),
         b("🔖 Saqlangan" if await has("save") else "🔖 Saqlash", f"news:r:{a.id}:save")],
        [share],
    ]
    if is_admin_id(user):
        rows.append([b("📣 Yuborish", f"admin:news_push:{a.id}"), b("🗑 O'chirish", f"admin:news_del:{a.id}")])
        rows.append([b("✏️ Tahrirlash", f"admin:news_edit:{a.id}"), b("⏰ Vaqt", f"admin:news_when:{a.id}")])
    rows.append(back_row(t, "news:list"))
    return kb(rows)


@router.callback_query(F.data.regexp(r"^news:v:\d+$"))
async def view(cb: CallbackQuery, session: AsyncSession, user: User, bot: Bot, t: Translator) -> None:
    a = await session.get(Announcement, arg(cb.data, 2))
    if a is None:
        await cb.answer("❌ Topilmadi", show_alert=True)
        return
    markup = await item_keyboard(session, a, user, bot, t)
    text = news_text(a)
    if is_admin_id(user) and a.publish_at:
        state = "✅ yuborilgan" if a.pushed_at else "⏳ kutilmoqda"
        text += f"\n\n⏰ <b>Rejalashtirilgan:</b> {fmt_local(a.publish_at)} ({state})"
    if a.media_file_id and isinstance(cb.message, Message):
        send = {"photo": cb.message.answer_photo, "video": cb.message.answer_video}.get(
            a.media_type or "", cb.message.answer_document
        )
        await send(a.media_file_id, caption=text[:1024], reply_markup=markup)
        await cb.answer()
    else:
        await show(cb, text, markup)


@router.callback_query(F.data.regexp(r"^news:r:\d+:(like|save)$"))
async def react(cb: CallbackQuery, session: AsyncSession, user: User, bot: Bot, t: Translator) -> None:
    aid, kind = arg(cb.data, 2), (cb.data or "").split(":")[3]
    a = await session.get(Announcement, aid)
    if a is None:
        await cb.answer("❌ Topilmadi", show_alert=True)
        return
    existing = await session.scalar(select(NewsReaction).where(
        NewsReaction.announcement_id == aid, NewsReaction.user_id == user.id, NewsReaction.kind == kind))
    if existing:
        await session.delete(existing)
    else:
        session.add(NewsReaction(announcement_id=aid, user_id=user.id, kind=kind))
    await session.flush()
    if isinstance(cb.message, Message):
        await cb.message.edit_reply_markup(reply_markup=await item_keyboard(session, a, user, bot, t))
    await cb.answer("✅")


# ---------- yaratish (o'qituvchi: sinfga; admin: admin_content orqali kiradi) ----------
@router.callback_query(F.data == "news:tnew")
async def teacher_new(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    if await require_staff(cb, user, t):
        await class_chooser(cb, session, t, "news:tcls", "🏫 <b>E'lon qaysi sinfga yuboriladi?</b>")


@router.callback_query(F.data.regexp(r"^news:tcls:\d+$"))
async def teacher_class(cb: CallbackQuery, state: FSMContext, user: User, t: Translator) -> None:
    if not await require_staff(cb, user, t):
        return
    await state.set_state(NewsForm.title)
    await state.update_data(class_id=arg(cb.data, 2), by_admin=False)
    await show(cb, "📝 E'lon sarlavhasini yuboring (maks. 100 belgi).\n(Bekor qilish: /cancel)")


@router.message(StateFilter(NewsForm.title), F.text)
async def got_title(message: Message, state: FSMContext) -> None:
    title = (message.text or "").strip()
    if len(title) > 100:
        await message.answer("⚠️ Sarlavha 100 belgidan oshmasin.")
        return
    await state.update_data(title=title)
    await state.set_state(NewsForm.body)
    await message.answer("✍️ Endi matnini yuboring (maks. 800 belgi).")


@router.message(StateFilter(NewsForm.body), F.text)
async def got_body(message: Message, state: FSMContext) -> None:
    body = (message.text or "").strip()
    if len(body) > 800:
        await message.answer("⚠️ Matn 800 belgidan oshmasin.")
        return
    await state.update_data(body=body)
    await state.set_state(NewsForm.media)
    await message.answer(
        "🖼 Rasm, video yoki hujjat biriktirmoqchimisiz? Yuboring yoki o'tkazib yuboring.",
        reply_markup=kb([[b("⏭ O'tkazib yuborish", "news:skip")]]),
    )


async def _finish(
    msg: Message, state: FSMContext, session: AsyncSession, user: User, bot: Bot, t: Translator,
    media_type: str | None, file_id: str | None,
) -> None:
    data = await state.get_data()
    await state.clear()
    a = Announcement(
        title=data["title"], body=data["body"], author_id=user.id, class_id=data.get("class_id"),
        media_type=media_type, media_file_id=file_id,
    )
    session.add(a)
    session.add(AuditLog(actor_telegram_id=user.telegram_id, action="news.create", details=data["title"]))
    await session.flush()
    await session.refresh(a)
    if data.get("by_admin"):
        rows = [
            [b("📣 Hozir yuborish", f"admin:news_push:{a.id}")],
            [b("⏰ Vaqtni belgilash", f"admin:news_when:{a.id}")],
            [b("✏️ Tahrirlash", f"admin:news_edit:{a.id}"), b("👁 Ko'rish", f"news:v:{a.id}")],
            back_row(t, "admin:news"),
        ]
        await msg.answer("✅ Yangilik saqlandi. Nima qilamiz?", reply_markup=kb(rows))
    else:
        ids = [u.telegram_id for u in await audience(session, a.class_id) if u.telegram_id != user.telegram_id]
        start_broadcast(bot, ids, a)
        await msg.answer(f"✅ E'lon saqlandi va {len(ids)} ta foydalanuvchiga yuborilmoqda.", reply_markup=kb([back_row(t)]))


@router.message(StateFilter(NewsForm.media), F.photo | F.video | F.document)
async def got_media(message: Message, state: FSMContext, session: AsyncSession, user: User, bot: Bot, t: Translator) -> None:
    if message.photo:
        mt, fid = "photo", message.photo[-1].file_id
    elif message.video:
        mt, fid = "video", message.video.file_id
    else:
        mt, fid = "document", message.document.file_id  # type: ignore[union-attr]
    await _finish(message, state, session, user, bot, t, mt, fid)


@router.callback_query(StateFilter(NewsForm.media), F.data == "news:skip")
async def skip_media(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, bot: Bot, t: Translator) -> None:
    if isinstance(cb.message, Message):
        await _finish(cb.message, state, session, user, bot, t, None, None)
    await cb.answer()


def start_text_broadcast(bot: Bot, tg_ids: list[int], text: str) -> None:
    """Oddiy matnli xabarni orqa fonda yuboradi (saqlamaydi)."""
    task = asyncio.create_task(send_news(bot, tg_ids, text, None, None))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
