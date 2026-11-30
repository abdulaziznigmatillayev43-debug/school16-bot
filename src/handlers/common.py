from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from src.models import User
from src.services.school import children_of, get_classes
from src.utils.common import b, back_row, grid, is_staff, kb
from src.utils.i18n import Translator
from src.utils.ui import show


async def require_staff(cb: CallbackQuery, user: User, t: Translator) -> bool:
    if is_staff(user):
        return True
    await cb.answer(t("no_access") + "\n(O'qituvchi akkaunti administrator tasdig'ini kutmoqda)", show_alert=True)
    return False


async def class_chooser(cb: CallbackQuery, session: AsyncSession, t: Translator, prefix: str, title: str) -> None:
    classes = await get_classes(session)
    if not classes:
        await show(cb, "🏫 Hali sinflar qo'shilmagan. Administrator sinflarni qo'shishi kerak.", kb([back_row(t)]))
        return
    rows = grid([b(c.name, f"{prefix}:{c.id}") for c in classes], 3)
    rows.append(back_row(t))
    await show(cb, title, kb(rows))


async def pick_student(
    cb: CallbackQuery, session: AsyncSession, user: User, t: Translator, base: str, sid: int | None = None
) -> User | None:
    """O'quvchi uchun o'zini, ota-ona uchun tanlangan farzandini qaytaradi (kerak bo'lsa tanlash menyusini ko'rsatadi)."""
    if user.role == "student":
        return user
    if user.role != "parent":
        await cb.answer(t("no_access"), show_alert=True)
        return None
    kids = await children_of(session, user.id)
    if not kids:
        await show(
            cb,
            "👨‍👩‍👧 Avval farzandingizni ulang.\n\nFarzandingiz botda <b>O'quvchi</b> sifatida kirib, Profil bo'limidagi "
            "<b>ulanish kodini</b> sizga beradi.",
            kb([[b("⚙️ Profil", "profile:menu")], back_row(t)]),
        )
        return None
    if sid:
        for k in kids:
            if k.id == sid:
                return k
    if len(kids) == 1:
        return kids[0]
    rows = [[b(f"👤 {k.full_name}", f"{base}:{k.id}")] for k in kids]
    rows.append(back_row(t))
    await show(cb, "👨‍👩‍👧 Farzandni tanlang:", kb(rows))
    return None


async def need_class(cb: CallbackQuery, t: Translator, student: User, own: bool) -> bool:
    if student.class_id:
        return True
    if own:
        await show(cb, "⚠️ Avval sinfingizni tanlang.", kb([[b("🏫 Sinfni tanlash", "profile:class")], back_row(t)]))
    else:
        await show(cb, "⚠️ Farzandingiz hali sinfini tanlamagan.", kb([back_row(t)]))
    return False
