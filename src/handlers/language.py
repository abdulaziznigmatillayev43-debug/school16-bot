from aiogram import F, Router
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from src.keyboards.main import language_keyboard
from src.models import User
from src.utils.i18n import LANGS, Translator, make_translator
from src.utils.ui import show, show_panel

router = Router(name="language")


@router.callback_query(F.data == "lang:menu")
async def lang_menu(cb: CallbackQuery, t: Translator) -> None:
    await show(cb, t("lang_menu"), language_keyboard(t))


@router.callback_query(F.data.startswith("lang:set:"))
async def lang_set(cb: CallbackQuery, user: User, session: AsyncSession) -> None:
    code = (cb.data or "").rsplit(":", 1)[1]
    if code not in LANGS:
        await cb.answer()
        return
    user.language = code
    t = make_translator(code)
    await show_panel(cb, user, t, session)
    await cb.answer(t("lang_changed"))
