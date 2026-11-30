from html import escape

from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.handlers.common import class_chooser, require_staff
from src.models import Quiz, QuizQuestion, QuizResult, Role, User
from src.services.school import audience, class_name
from src.states.forms import QuizForm
from src.utils.common import arg, b, back_row, grid, is_admin_id, is_staff, kb, notify
from src.utils.i18n import Translator
from src.utils.quizparse import HELP, parse_quiz
from src.utils.ui import show

router = Router(name="quiz")
LETTERS = "ABCDEF"


# ---------- o'quvchi ----------
@router.callback_query(F.data == "qz:list")
async def list_(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    if user.role != Role.STUDENT.value or not user.class_id:
        await show(cb, "📝 Testlar faqat sinfi tanlangan o'quvchilar uchun.", kb([[b("⚙️ Profil", "profile:menu")], back_row(t)]))
        return
    quizzes = (await session.scalars(select(Quiz).where(Quiz.class_id == user.class_id).order_by(Quiz.id.desc()).limit(10))).all()
    done = {r.quiz_id: r for r in (await session.scalars(select(QuizResult).where(QuizResult.user_id == user.id))).all()}
    rows = [
        [b((f"✅ {done[q.id].score}/{done[q.id].total} · " if q.id in done else "▶️ ") + q.title[:35], f"qz:start:{q.id}")]
        for q in quizzes
    ]
    rows.append(back_row(t))
    await show(cb, "📝 <b>Testlar</b>" + ("" if quizzes else "\n\n<i>Sinfingiz uchun test yo'q.</i>"), kb(rows))


async def _question(cb: CallbackQuery, session: AsyncSession, quiz_id: int, qi: int, t: Translator) -> None:
    questions = (await session.scalars(select(QuizQuestion).where(QuizQuestion.quiz_id == quiz_id).order_by(QuizQuestion.id))).all()
    q = questions[qi]
    options = q.options.split("\n")
    text = f"📝 <b>Savol {qi + 1}/{len(questions)}</b>\n\n{escape(q.text)}\n\n" + "\n".join(
        f"<b>{LETTERS[i]})</b> {escape(o)}" for i, o in enumerate(options)
    )
    rows = grid([b(LETTERS[i], f"qz:a:{quiz_id}:{qi}:{i}") for i in range(len(options))], 3)
    await show(cb, text, kb(rows))


@router.callback_query(F.data.regexp(r"^qz:start:\d+$"))
async def start(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, t: Translator) -> None:
    qid = arg(cb.data, 2)
    quiz = await session.get(Quiz, qid)
    if quiz is None or user.role != Role.STUDENT.value or quiz.class_id != user.class_id:
        await cb.answer(t("no_access"), show_alert=True)
        return
    prev = await session.scalar(select(QuizResult).where(QuizResult.quiz_id == qid, QuizResult.user_id == user.id))
    if prev:
        await show(cb, f"✅ Siz bu testni topshirgansiz: <b>{prev.score}/{prev.total}</b>", kb([back_row(t, "qz:list")]))
        return
    await state.set_state(QuizForm.taking)
    await state.update_data(qid=qid, qi=0, answers={})
    await _question(cb, session, qid, 0, t)


@router.callback_query(StateFilter(QuizForm.taking), F.data.regexp(r"^qz:a:\d+:\d+:\d+$"))
async def answer(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, t: Translator) -> None:
    qid, qi, oi = arg(cb.data, 2), arg(cb.data, 3), arg(cb.data, 4)
    data = await state.get_data()
    if data.get("qid") != qid or data.get("qi") != qi:
        await cb.answer("Bu savol allaqachon javoblangan")
        return
    answers = dict(data["answers"])
    answers[str(qi)] = oi
    questions = (await session.scalars(select(QuizQuestion).where(QuizQuestion.quiz_id == qid).order_by(QuizQuestion.id))).all()
    if qi + 1 < len(questions):
        await state.update_data(qi=qi + 1, answers=answers)
        await _question(cb, session, qid, qi + 1, t)
        return
    await state.clear()
    score = sum(1 for i, q in enumerate(questions) if answers.get(str(i)) == q.correct)
    session.add(QuizResult(quiz_id=qid, user_id=user.id, score=score, total=len(questions)))
    wrong = [f"{i + 1}) to'g'ri javob: {LETTERS[q.correct]}" for i, q in enumerate(questions) if answers.get(str(i)) != q.correct]
    text = f"🏁 <b>Test yakunlandi!</b>\n\nNatija: <b>{score}/{len(questions)}</b>"
    if wrong:
        text += "\n\n❌ Xatolar:\n" + "\n".join(wrong[:15])
    await show(cb, text, kb([back_row(t, "qz:list")]))


# ---------- o'qituvchi / admin ----------
@router.callback_query(F.data == "qz:new")
async def new(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    if await require_staff(cb, user, t):
        await class_chooser(cb, session, t, "qz:cls", "🏫 <b>Test qaysi sinf uchun?</b>")


@router.callback_query(F.data.regexp(r"^qz:cls:\d+$"))
async def new_class(cb: CallbackQuery, state: FSMContext, user: User, t: Translator) -> None:
    if not await require_staff(cb, user, t):
        return
    await state.set_state(QuizForm.title)
    await state.update_data(cid=arg(cb.data, 2))
    await show(cb, "📝 Test nomini yuboring (masalan: Algebra, 1-chorak).\n(Bekor qilish: /cancel)")


@router.message(StateFilter(QuizForm.title), F.text)
async def got_title(message: Message, state: FSMContext) -> None:
    await state.update_data(title=(message.text or "").strip()[:150])
    await state.set_state(QuizForm.body)
    await message.answer(HELP + "\n\n💡 AI Modullar › Quiz Generator shu formatda test yozib beradi.")


@router.message(StateFilter(QuizForm.body), F.text)
async def got_body(message: Message, state: FSMContext, session: AsyncSession, user: User, bot: Bot, t: Translator) -> None:
    try:
        parsed = parse_quiz(message.text or "")
    except ValueError as exc:
        await message.answer(f"⚠️ {escape(str(exc))}\n\nQayta yuboring yoki /cancel.")
        return
    data = await state.get_data()
    await state.clear()
    quiz = Quiz(title=data["title"], class_id=data["cid"], creator_id=user.id)
    session.add(quiz)
    await session.flush()
    for text, options, correct in parsed:
        session.add(QuizQuestion(quiz_id=quiz.id, text=text, options="\n".join(options), correct=correct))
    cname = await class_name(session, data["cid"])
    await notify(bot, session, await audience(session, data["cid"]), f"📝 Yangi test ({cname}): {data['title']}")
    await message.answer(f"✅ Test yaratildi: <b>{len(parsed)}</b> ta savol. Sinfga xabar yuborildi.", reply_markup=kb([back_row(t)]))


@router.callback_query(F.data == "qz:mine")
async def mine(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    if not is_staff(user):
        await cb.answer(t("no_access"), show_alert=True)
        return
    q = select(Quiz).order_by(Quiz.id.desc()).limit(10)
    if not is_admin_id(user):
        q = q.where(Quiz.creator_id == user.id)
    quizzes = (await session.scalars(q)).all()
    rows = [[b(f"📝 {z.title[:40]}", f"qz:res:{z.id}")] for z in quizzes]
    rows.append([b("➕ Yangi test", "qz:new")])
    rows.append(back_row(t))
    await show(cb, "📝 <b>Testlar</b>" + ("" if quizzes else "\n\n<i>Hozircha test yo'q.</i>"), kb(rows))


@router.callback_query(F.data.regexp(r"^qz:res:\d+$"))
async def results(cb: CallbackQuery, session: AsyncSession, user: User, t: Translator) -> None:
    if not is_staff(user):
        await cb.answer(t("no_access"), show_alert=True)
        return
    quiz = await session.get(Quiz, arg(cb.data, 2))
    if quiz is None:
        await cb.answer("❌ Topilmadi", show_alert=True)
        return
    rows = (await session.execute(
        select(User.full_name, QuizResult.score, QuizResult.total)
        .join(User, User.id == QuizResult.user_id).where(QuizResult.quiz_id == quiz.id).order_by(QuizResult.score.desc())
    )).all()
    lines = [f"{i + 1}. {escape(n)} — <b>{s}/{tot}</b>" for i, (n, s, tot) in enumerate(rows)]
    text = f"📝 <b>{escape(quiz.title)}</b> · {escape(await class_name(session, quiz.class_id))}\n\n" + (
        "\n".join(lines) if lines else "<i>Hali hech kim topshirmagan.</i>"
    )
    await show(cb, text, kb([back_row(t, "qz:mine")]))
