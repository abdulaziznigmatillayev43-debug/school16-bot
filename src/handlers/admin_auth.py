from datetime import timedelta

import pyotp
from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from src.filters.admin import IsAdminId, session_valid
from src.keyboards.main import panel_keyboard
from src.models import Role, User
from src.states.forms import TwoFA
from src.utils.common import utcnow
from src.utils.i18n import Translator

router = Router(name="admin_auth")
router.message.filter(IsAdminId())
router.callback_query.filter(IsAdminId())
SESSION = timedelta(hours=12)


async def _enter(message: Message, user: User, t: Translator) -> None:
    user.role, user.is_verified = Role.ADMIN.value, True
    await message.answer(t("panel_admin"), reply_markup=panel_keyboard(Role.ADMIN.value, t))


@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext, user: User, t: Translator) -> None:
    await state.clear()
    if not session_valid(user):
        await state.set_state(TwoFA.login)
        await message.answer("🔐 <b>2FA</b>\n\nAutentifikator ilovasidagi 6 xonali kodni yuboring.")
        return
    await _enter(message, user, t)


@router.message(StateFilter(TwoFA.login), F.text)
async def login(message: Message, state: FSMContext, user: User, t: Translator) -> None:
    if user.totp_secret and pyotp.TOTP(user.totp_secret).verify((message.text or "").strip(), valid_window=1):
        user.admin_session_until = utcnow() + SESSION
        await state.clear()
        await _enter(message, user, t)
    else:
        await message.answer("❌ Noto'g'ri kod. Qayta urinib ko'ring yoki /cancel.")


@router.message(Command("2fa"))
async def cmd_2fa(message: Message, state: FSMContext, user: User) -> None:
    await state.clear()
    if user.totp_enabled:
        if not session_valid(user):
            await message.answer("Avval /admin orqali kiring.")
            return
        await state.set_state(TwoFA.disable)
        await message.answer("🔓 2FA ni o'chirish uchun joriy 6 xonali kodni yuboring.")
        return
    secret = pyotp.random_base32()
    user.totp_secret = secret
    await state.set_state(TwoFA.confirm)
    uri = pyotp.TOTP(secret).provisioning_uri(name=str(user.telegram_id), issuer_name="16-MAKTAB Bot")
    await message.answer(
        "🔐 <b>2FA ni yoqish</b>\n\n1. Google Authenticator / Microsoft Authenticator ilovasini oching.\n"
        f"2. «Kalit kiritish» orqali shu maxfiy kalitni qo'shing:\n<code>{secret}</code>\n\n"
        f"(yoki havola: <code>{uri}</code>)\n\n3. Ilova ko'rsatgan 6 xonali kodni shu yerga yuboring.\n"
        "⚠️ Kalitni hech kimga bermang. Bekor qilish: /cancel"
    )


@router.message(StateFilter(TwoFA.confirm), F.text)
async def confirm(message: Message, state: FSMContext, user: User) -> None:
    if user.totp_secret and pyotp.TOTP(user.totp_secret).verify((message.text or "").strip(), valid_window=1):
        user.totp_enabled = True
        user.admin_session_until = utcnow() + SESSION
        await state.clear()
        await message.answer("✅ 2FA yoqildi. Endi /admin uchun har 12 soatda kod so'raladi.")
    else:
        await message.answer("❌ Kod noto'g'ri. Ilovadagi joriy kodni yuboring yoki /cancel.")


@router.message(StateFilter(TwoFA.disable), F.text)
async def disable(message: Message, state: FSMContext, user: User) -> None:
    if user.totp_secret and pyotp.TOTP(user.totp_secret).verify((message.text or "").strip(), valid_window=1):
        user.totp_enabled, user.totp_secret, user.admin_session_until = False, None, None
        await state.clear()
        await message.answer("🔓 2FA o'chirildi.")
    else:
        await message.answer("❌ Kod noto'g'ri.")


@router.callback_query(F.data.startswith("admin:"))
async def expired(cb: CallbackQuery) -> None:
    """IsAdmin o'tmagan (admin ID bor, lekin 2FA sessiyasi tugagan) holat."""
    await cb.answer("🔐 Sessiya tugagan. /admin yuboring.", show_alert=True)
