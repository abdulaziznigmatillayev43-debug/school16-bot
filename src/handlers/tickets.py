from html import escape

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.keyboards.main import back_keyboard, ticket_menu_keyboard
from src.models import TicketKind, User
from src.services.content import TicketService
from src.states.forms import TicketForm
from src.utils.i18n import Translator
from src.utils.ui import show

router = Router(name="tickets")
MAX_LEN = 1500


@router.callback_query(F.data == "ticket:menu")
async def ticket_menu(cb: CallbackQuery, t: Translator) -> None:
    await show(cb, t("ticket_menu"), ticket_menu_keyboard(t))


@router.callback_query(F.data.startswith("ticket:new:"))
async def ticket_new(cb: CallbackQuery, state: FSMContext, t: Translator) -> None:
    kind = (cb.data or "").rsplit(":", 1)[1]
    if kind not in {k.value for k in TicketKind}:
        await cb.answer()
        return
    await state.set_state(TicketForm.text)
    await state.update_data(kind=kind)
    await show(cb, t("ticket_prompt"))


@router.message(TicketForm.text, F.text)
async def ticket_text(
    message: Message, state: FSMContext, session: AsyncSession, user: User, bot: Bot, t: Translator
) -> None:
    text = (message.text or "").strip()
    if len(text) > MAX_LEN:
        await message.answer(t("too_long", n=MAX_LEN))
        return
    kind = (await state.get_data())["kind"]
    ticket = await TicketService(session).create(user, kind, text)
    await state.clear()
    await message.answer(t("ticket_saved", tid=ticket.tracking_id), reply_markup=back_keyboard(t))
    for admin_id in settings.admin_ids:
        try:
            await bot.send_message(
                admin_id,
                f"🎫 <b>Yangi murojaat</b> <code>{ticket.tracking_id}</code>\n"
                f"👤 {escape(user.full_name)} ({user.role})\n📌 {kind}\n\n{escape(text)}",
            )
        except Exception:  # admin botni bloklagan bo'lishi mumkin
            continue


@router.callback_query(F.data == "ticket:track")
async def ticket_track(cb: CallbackQuery, state: FSMContext, t: Translator) -> None:
    await state.set_state(TicketForm.tracking)
    await show(cb, t("ticket_track_prompt"))


@router.message(TicketForm.tracking, F.text)
async def ticket_track_input(
    message: Message, state: FSMContext, session: AsyncSession, user: User, t: Translator
) -> None:
    ticket = await TicketService(session).find_for_user(user, message.text or "")
    await state.clear()
    if ticket is None:
        await message.answer(t("ticket_not_found"), reply_markup=back_keyboard(t))
        return
    await message.answer(
        t(
            "ticket_status",
            tid=ticket.tracking_id,
            kind=t(f"tk_{ticket.kind}"),
            status=t(f"status_{ticket.status}"),
        ),
        reply_markup=back_keyboard(t),
    )
