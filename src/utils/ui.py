from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from src.keyboards.main import panel_keyboard, role_keyboard
from src.models import Role, User
from src.services.school import children_of
from src.utils.i18n import Translator


async def show(cb: CallbackQuery, text: str, kb: InlineKeyboardMarkup | None = None) -> None:
    """Xabarni tahrirlaydi (dashboard uslubi); iloji bo'lmasa yangi xabar yuboradi."""
    if isinstance(cb.message, Message):
        try:
            await cb.message.edit_text(text, reply_markup=kb)
        except TelegramBadRequest:
            await cb.message.answer(text, reply_markup=kb)
    await cb.answer()


async def reply(cb: CallbackQuery, text: str, kb: InlineKeyboardMarkup | None = None) -> None:
    """Doim yangi xabar yuboradi (media xabarlar uchun)."""
    if isinstance(cb.message, Message):
        await cb.message.answer(text, reply_markup=kb)
    await cb.answer()


async def show_panel(cb: CallbackQuery, user: User, t: Translator, session: AsyncSession | None = None) -> None:
    if user.role == Role.NONE.value:
        await show(cb, t("welcome"), role_keyboard(t))
        return
    text = t(f"panel_{user.role}")
    if user.role == Role.TEACHER.value and not user.is_verified:
        text += f"\n\n{t('teacher_pending')}"
    if user.role == Role.STUDENT.value and not user.class_id:
        text += "\n\n⚠️ <i>Sinfingiz tanlanmagan: Profil › Sinfni tanlash.</i>"
    if user.role == Role.PARENT.value and session is not None and not await children_of(session, user.id):
        text += "\n\n⚠️ <i>Farzandingiz ulanmagan: Profil › Farzandni ulash.</i>"
    await show(cb, text, panel_keyboard(user.role, t))
