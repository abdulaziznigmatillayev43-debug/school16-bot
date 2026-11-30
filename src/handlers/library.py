from html import escape

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.handlers.common import require_staff
from src.models import LibraryItem, User
from src.states.forms import LibForm
from src.utils.common import arg, b, back_row, grid, is_admin_id, is_staff, kb
from src.utils.i18n import Translator
from src.utils.ui import show

router = Router(name="library")
CATS = ["Darslik", "Kitob", "Video dars", "Taqdimot", "Boshqa"]
ICONS = {"document": "📄", "video": "🎬", "photo": "🖼"}


@router.callback_query(F.data == "lib:menu")
async def menu(cb: CallbackQuery, state: FSMContext, user: User, t: Translator) -> None:
    await state.clear()
    rows = grid([b(f"📂 {c}", f"lib:cat:{i}") for i, c in enumerate(CATS)], 2)
    rows.append([b("🔎 Qidirish", "lib:search")])
    if is_staff(user):
        rows.append([b("➕ Fayl yuklash", "lib:upload")])
    rows.append(back_row(t))
    await show(cb, "📖 <b>Elektron kutubxona</b>\n\nPDF, DOCX, PPTX va video darslar.\nKategoriyani tanlang yoki qidiring 👇", kb(rows))


def _items_kb(items: list[LibraryItem], t: Translator) -> list[list]:
    rows = [[b(f"{ICONS.get(i.file_type, '📄')} {i.title[:45]}", f"lib:get:{i.id}")] for i in items]
    rows.append(back_row(t, "lib:menu"))
    return rows


@router.callback_query(F.data.regexp(r"^lib:cat:\d+$"))
async def category(cb: CallbackQuery, session: AsyncSession, t: Translator) -> None:
    idx = arg(cb.data, 2)
    if idx >= len(CATS):
        await cb.answer()
        return
    q = select(LibraryItem).where(LibraryItem.category == CATS[idx]).order_by(LibraryItem.id.desc()).limit(15)
    items = list((await session.scalars(q)).all())
    await show(cb, f"📂 <b>{CATS[idx]}</b>" + ("" if items else "\n\n<i>Hozircha fayl yo'q.</i>"), kb(_items_kb(items, t)))


@router.callback_query(F.data.regexp(r"^lib:get:\d+$"))
async def get(cb: CallbackQuery, session: AsyncSession, user: User) -> None:
    item = await session.get(LibraryItem, arg(cb.data, 2))
    if item is None or not isinstance(cb.message, Message):
        await cb.answer("❌ Topilmadi", show_alert=True)
        return
    caption = f"{escape(item.title)}" + (f"\n📘 {escape(item.subject)}" if item.subject else "")
    markup = kb([[b("🗑 O'chirish", f"admin:lib_del:{item.id}")]]) if is_admin_id(user) else None
    send = {"video": cb.message.answer_video, "photo": cb.message.answer_photo}.get(item.file_type, cb.message.answer_document)
    await send(item.file_id, caption=caption, reply_markup=markup)
    await cb.answer()


@router.callback_query(F.data == "lib:search")
async def search_start(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(LibForm.search)
    await show(cb, "🔎 Sarlavha yoki fan nomini yozing.\n(Bekor qilish: /cancel)")


@router.message(StateFilter(LibForm.search), F.text)
async def search_do(message: Message, state: FSMContext, session: AsyncSession, t: Translator) -> None:
    await state.clear()
    term = f"%{(message.text or '').strip()[:50]}%"
    q = select(LibraryItem).where(or_(LibraryItem.title.ilike(term), LibraryItem.subject.ilike(term))).limit(15)
    items = list((await session.scalars(q)).all())
    await message.answer("🔎 <b>Natijalar</b>" + ("" if items else "\n\n<i>Hech narsa topilmadi.</i>"), reply_markup=kb(_items_kb(items, t)))


# ---------- yuklash (o'qituvchi / admin) ----------
@router.callback_query(F.data == "lib:upload")
async def upload(cb: CallbackQuery, user: User, t: Translator) -> None:
    if not await require_staff(cb, user, t):
        return
    rows = grid([b(c, f"lib:ucat:{i}") for i, c in enumerate(CATS)], 2)
    rows.append(back_row(t, "lib:menu"))
    await show(cb, "📂 <b>Qaysi kategoriyaga yuklaysiz?</b>", kb(rows))


@router.callback_query(F.data.regexp(r"^lib:ucat:\d+$"))
async def upload_cat(cb: CallbackQuery, state: FSMContext, user: User, t: Translator) -> None:
    if not await require_staff(cb, user, t):
        return
    await state.set_state(LibForm.file)
    await state.update_data(cat=CATS[min(arg(cb.data, 2), len(CATS) - 1)])
    await show(cb, "📎 Faylni yuboring (PDF, DOCX, PPTX, video...).\n(Bekor qilish: /cancel)")


@router.message(StateFilter(LibForm.file), F.document | F.video | F.photo)
async def upload_file(message: Message, state: FSMContext) -> None:
    if message.document:
        ft, fid, name = "document", message.document.file_id, message.document.file_name or ""
    elif message.video:
        ft, fid, name = "video", message.video.file_id, message.video.file_name or ""
    else:
        ft, fid, name = "photo", message.photo[-1].file_id, ""
    await state.update_data(file_id=fid, file_type=ft)
    await state.set_state(LibForm.title)
    await message.answer(f"✍️ Fayl sarlavhasini yozing{f' (masalan: {name})' if name else ''}.")


@router.message(StateFilter(LibForm.title), F.text)
async def upload_title(message: Message, state: FSMContext) -> None:
    await state.update_data(title=(message.text or "").strip()[:200])
    await state.set_state(LibForm.subject)
    await message.answer("📘 Qaysi fanga tegishli? Fan nomini yozing yoki <code>-</code>.")


@router.message(StateFilter(LibForm.subject), F.text)
async def upload_subject(message: Message, state: FSMContext, session: AsyncSession, user: User, t: Translator) -> None:
    data = await state.get_data()
    await state.clear()
    subject = (message.text or "").strip()
    session.add(LibraryItem(
        title=data["title"], category=data["cat"], subject="" if subject == "-" else subject[:100],
        file_id=data["file_id"], file_type=data["file_type"], uploader_id=user.id,
    ))
    await message.answer("✅ Fayl kutubxonaga qo'shildi.", reply_markup=kb([[b("📖 Kutubxona", "lib:menu")], back_row(t)]))
