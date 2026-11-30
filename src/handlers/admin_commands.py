"""Administrator uchun tezkor matnli buyruqlar (menyuga kirmasdan, bir qatorda)."""
from html import escape

from aiogram import Bot, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.filters.admin import IsAdmin
from src.handlers.news import start_broadcast, start_text_broadcast
from src.models import Announcement, SchoolClass, User
from src.services.admin import AdminService
from src.services.schedule import get_week, set_day, week_text
from src.services.school import audience
from src.utils.common import WEEKDAYS, fmt_local, notify, parse_local_dt, utcnow
from src.utils.schedparse import weekday_of

router = Router(name="admin_commands")
router.message.filter(IsAdmin())

HELP = (
    "🛠 <b>Admin buyruqlari</b>\n\n"
    "<b>/yangilik</b> <code>[sinf |] sarlavha | matn</code>\nYangilikni saqlaydi va darhol yuboradi.\n"
    "<i>/yangilik Bayram | Ertaga dam olamiz</i>\n<i>/yangilik 9-A | Test | Ertaga test bo'ladi</i>\n\n"
    "<b>/rejalash</b> <code>DD.MM.YYYY HH:MM | [sinf |] sarlavha | matn</code>\nBelgilangan vaqtda (Toshkent) yuboradi.\n"
    "<i>/rejalash 25.12.2026 09:00 | Qutlov | Yangi yil bilan!</i>\n\n"
    "<b>/xabar</b> <code>[sinf |] matn</code>\nOddiy xabarni hamma yoki sinfga yuboradi (saqlamaydi).\n\n"
    "<b>/jadval</b> <code>sinf</code> — haftalik jadvalni ko'rsatadi.\n"
    "<b>/jadval</b> <code>sinf kun darslar</code> — kunni o'zgartiradi, darslarni <code>;</code> bilan ajrating.\n"
    "<i>/jadval 9-A dush 1. Matematika 08:30; 2. Fizika 09:25</i>\n"
    "Kunni tozalash: <i>/jadval 9-A dush -</i>\n\n"
    "📥 <b>Excel:</b> dars jadvali .xlsx faylini shu yerga yuboring — bot tahlil qilib, hamma sinfga joylaydi.\n\n"
    "<b>/stat</b> — qisqa statistika\n<b>/admin</b> — admin panel • <b>/2fa</b> — 2FA"
)


async def _class_by_name(session: AsyncSession, name: str) -> SchoolClass | None:
    return await session.scalar(select(SchoolClass).where(func.lower(SchoolClass.name) == name.strip().lower()))


def _split(args: str | None) -> list[str]:
    return [p.strip() for p in (args or "").split("|")]


@router.message(Command("help_admin"))
async def help_admin(message: Message) -> None:
    await message.answer(HELP)


@router.message(Command("yangilik"))
async def cmd_news(message: Message, command: CommandObject, session: AsyncSession, user: User, bot: Bot) -> None:
    parts = _split(command.args)
    cls = None
    if len(parts) == 3:
        cls = await _class_by_name(session, parts[0])
        if cls is None:
            await message.answer(f"❌ «{escape(parts[0])}» sinfi topilmadi.")
            return
        parts = parts[1:]
    if len(parts) != 2 or not all(parts) or len(parts[0]) > 100 or len(parts[1]) > 800:
        await message.answer("Format: <code>/yangilik [sinf |] sarlavha | matn</code>\n(sarlavha ≤100, matn ≤800 belgi). Yordam: /help_admin")
        return
    a = Announcement(title=parts[0], body=parts[1], author_id=user.id, class_id=cls.id if cls else None)
    session.add(a)
    await session.flush()
    await session.refresh(a)
    ids = [u.telegram_id for u in await audience(session, a.class_id) if u.telegram_id != user.telegram_id]
    start_broadcast(bot, ids, a)
    await message.answer(f"✅ Yangilik saqlandi va {len(ids)} ta foydalanuvchiga yuborilmoqda.")


@router.message(Command("rejalash"))
async def cmd_schedule_news(message: Message, command: CommandObject, session: AsyncSession, user: User) -> None:
    parts = _split(command.args)
    usage = "Format: <code>/rejalash DD.MM.YYYY HH:MM | [sinf |] sarlavha | matn</code>"
    if len(parts) not in (3, 4):
        await message.answer(usage)
        return
    try:
        when = parse_local_dt(parts[0])
    except ValueError:
        await message.answer("⚠️ Sana/vaqt formati noto'g'ri.\n" + usage)
        return
    if when <= utcnow():
        await message.answer("⚠️ Vaqt o'tib ketgan.")
        return
    cls = None
    if len(parts) == 4:
        cls = await _class_by_name(session, parts[1])
        if cls is None:
            await message.answer(f"❌ «{escape(parts[1])}» sinfi topilmadi.")
            return
    title, body = parts[-2], parts[-1]
    if not title or not body or len(title) > 100 or len(body) > 800:
        await message.answer(usage)
        return
    session.add(Announcement(title=title, body=body, author_id=user.id, class_id=cls.id if cls else None, publish_at=when))
    await message.answer(f"⏰ Rejalashtirildi: <b>{fmt_local(when)}</b> da yuboriladi.")


@router.message(Command("xabar"))
async def cmd_broadcast(message: Message, command: CommandObject, session: AsyncSession, user: User, bot: Bot) -> None:
    parts = _split(command.args)
    cls = None
    if len(parts) == 2:
        cls = await _class_by_name(session, parts[0])
        if cls is None:
            await message.answer(f"❌ «{escape(parts[0])}» sinfi topilmadi.")
            return
        parts = parts[1:]
    if len(parts) != 1 or not parts[0] or len(parts[0]) > 3500:
        await message.answer("Format: <code>/xabar [sinf |] matn</code>")
        return
    ids = [u.telegram_id for u in await audience(session, cls.id if cls else None) if u.telegram_id != user.telegram_id]
    start_text_broadcast(bot, ids, escape(parts[0]))
    await message.answer(f"📣 {len(ids)} ta foydalanuvchiga yuborilmoqda.")


@router.message(Command("jadval"))
async def cmd_schedule(message: Message, command: CommandObject, session: AsyncSession, bot: Bot) -> None:
    args = (command.args or "").split(maxsplit=2)
    usage = "Format: <code>/jadval sinf</code> yoki <code>/jadval sinf kun 1. Dars; 2. Dars</code>"
    if not args:
        await message.answer(usage)
        return
    cls = await _class_by_name(session, args[0])
    if cls is None:
        await message.answer(f"❌ «{escape(args[0])}» sinfi topilmadi.")
        return
    if len(args) == 1:
        await message.answer(f"📆 <b>{escape(cls.name)}</b>\n\n" + week_text(await get_week(session, cls.id)))
        return
    wd = weekday_of(args[1])
    if wd is None or len(args) < 3:
        await message.answer("⚠️ Kun nomi noto'g'ri (dush, sesh, chor, pay, juma, shan).\n" + usage)
        return
    text = "\n".join(p.strip() for p in args[2].split(";") if p.strip())
    await set_day(session, cls.id, wd, None if text == "-" else text)
    if text != "-":
        await notify(bot, session, await audience(session, cls.id), f"🗓 Dars jadvali yangilandi: {WEEKDAYS[wd]}")
    await message.answer("🗑 Tozalandi." if text == "-" else f"✅ {escape(cls.name)} · {WEEKDAYS[wd]} jadvali saqlandi.")


@router.message(Command("stat"))
async def cmd_stat(message: Message, session: AsyncSession) -> None:
    s = await AdminService(session).stats()
    r = s["by_role"]
    await message.answer(
        f"📊 Foydalanuvchilar: <b>{s['users']}</b> (o'quvchi {r.get('student', 0)}, o'qituvchi {r.get('teacher', 0)}, "
        f"ota-ona {r.get('parent', 0)})\n🎫 Ochiq murojaatlar: <b>{s['open_tickets']}</b>"
    )
