from html import escape

from aiogram import F, Router
from aiogram.types import CallbackQuery
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models import Poll, PollVote, Role, User
from src.utils.common import arg, b, back_row, is_admin_id, kb
from src.utils.i18n import Translator
from src.utils.ui import show

router = Router(name="polls")


async def poll_results(session: AsyncSession, poll: Poll) -> tuple[list[str], list[int]]:
    options = poll.options.split("\n")
    rows = (await session.execute(
        select(PollVote.option_idx, func.count()).where(PollVote.poll_id == poll.id).group_by(PollVote.option_idx)
    )).all()
    counts = [0] * len(options)
    for idx, n in rows:
        if 0 <= idx < len(counts):
            counts[idx] = n
    return options, counts


def results_text(poll: Poll, options: list[str], counts: list[int]) -> str:
    total = sum(counts)
    lines = []
    for opt, n in zip(options, counts, strict=True):
        pct = n * 100 / total if total else 0
        bar = "█" * round(pct / 10) + "░" * (10 - round(pct / 10))
        lines.append(f"{escape(opt)}\n{bar} {pct:.0f}% ({n})")
    status = "🟢 Ochiq" if poll.is_open else "🔴 Yopilgan"
    return f"🗳 <b>{escape(poll.question)}</b>\n{status} · Ovozlar: <b>{total}</b>\n\n" + "\n\n".join(lines)


@router.callback_query(F.data == "poll:list")
async def list_(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    items = (await session.scalars(select(Poll).order_by(Poll.id.desc()).limit(10))).all()
    rows = [[b(("🟢 " if p.is_open else "🔴 ") + p.question[:45], f"poll:v:{p.id}")] for p in items]
    if is_admin_id(user):
        rows.append([b("➕ So'rovnoma yaratish", "admin:poll_new")])
    rows.append(back_row(t))
    await show(cb, "🗳 <b>So'rovnomalar</b>" + ("" if items else "\n\n<i>Hozircha so'rovnoma yo'q.</i>"), kb(rows))


async def poll_screen(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator, pid: int, note: str = "") -> None:
    poll = await session.get(Poll, pid)
    if poll is None:
        await cb.answer("❌ Topilmadi", show_alert=True)
        return
    voted = await session.scalar(select(PollVote.id).where(PollVote.poll_id == pid, PollVote.user_id == user.id))
    options, counts = await poll_results(session, poll)
    admin = is_admin_id(user)
    rows = []
    if poll.is_open and not voted and user.role != Role.NONE.value:
        rows = [[b(o[:40], f"poll:vote:{pid}:{i}")] for i, o in enumerate(options)]
        text = f"🗳 <b>{escape(poll.question)}</b>\n\nOvozingiz anonim hisoblanadi. Variantni tanlang 👇"
        if admin:
            text = results_text(poll, options, counts)
    else:
        text = results_text(poll, options, counts)
    if note:
        text = note + "\n\n" + text
    if admin:
        if poll.is_open:
            rows.append([b("🔒 Yopish", f"admin:poll_close:{pid}")])
        rows.append([b("📥 CSV eksport", f"admin:poll_export:{pid}"), b("🗑 O'chirish", f"admin:poll_del:{pid}")])
    rows.append(back_row(t, "poll:list"))
    await show(cb, text, kb(rows))


@router.callback_query(F.data.regexp(r"^poll:v:\d+$"))
async def view(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    await poll_screen(cb, session, user, t, arg(cb.data, 2))


@router.callback_query(F.data.regexp(r"^poll:vote:\d+:\d+$"))
async def vote(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    pid, idx = arg(cb.data, 2), arg(cb.data, 3)
    poll = await session.get(Poll, pid)
    if poll is None or not poll.is_open or idx >= len(poll.options.split("\n")):
        await cb.answer("❌ Ovoz berib bo'lmaydi", show_alert=True)
        return
    exists = await session.scalar(select(PollVote.id).where(PollVote.poll_id == pid, PollVote.user_id == user.id))
    if not exists:
        session.add(PollVote(poll_id=pid, user_id=user.id, option_idx=idx))
        await session.flush()
    await poll_screen(cb, session, user, t, pid, "✅ Ovozingiz qabul qilindi")
