import secrets

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.filters.admin import session_valid
from src.keyboards.main import MENUS, role_keyboard
from src.models import Role, User
from src.states.forms import TwoFA
from src.utils.i18n import Translator
from src.utils.ui import show, show_panel

router = Router(name="start")


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, t: Translator) -> None:
    await state.clear()
    await message.answer(t("welcome"), reply_markup=role_keyboard(t))


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext, t: Translator) -> None:
    await state.clear()
    await message.answer(t("cancelled"))


@router.callback_query(F.data == "nav:home")
async def nav_home(cb: CallbackQuery, state: FSMContext, t: Translator) -> None:
    await state.clear()
    await show(cb, t("welcome"), role_keyboard(t))


@router.callback_query(F.data == "nav:panel")
async def nav_panel(cb: CallbackQuery, state: FSMContext, user: User, t: Translator, session: AsyncSession) -> None:
    await state.clear()
    await show_panel(cb, user, t, session)


@router.callback_query(F.data.startswith("role:"))
async def choose_role(cb: CallbackQuery, state: FSMContext, user: User, t: Translator, session: AsyncSession) -> None:
    role = (cb.data or "").split(":", 1)[1]
    if role not in MENUS:
        await cb.answer()
        return
    if role == Role.ADMIN.value:
        if cb.from_user.id not in settings.admin_ids:
            await cb.answer(t("no_access"), show_alert=True)
            return
        if not session_valid(user):
            await state.set_state(TwoFA.login)
            await show(cb, "🔐 <b>2FA</b>\n\nAutentifikator ilovasidagi 6 xonali kodni yuboring.\n(Bekor qilish: /cancel)")
            return
        user.is_verified = True
    user.role = role
    if role == Role.STUDENT.value and not user.link_code:
        user.link_code = secrets.token_hex(3).upper()
    await show_panel(cb, user, t, session)
