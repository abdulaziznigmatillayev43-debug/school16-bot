import logging
from html import escape

from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.ai.client import AIError, AINotConfigured, ask
from src.ai.translate import LANG_LABELS, TranslateError, translate
from src.config import settings
from src.models import AiLog, User
from src.states.forms import AiForm, TrForm
from src.utils.common import b, back_row, grid, is_admin_id, kb, utcnow
from src.utils.i18n import Translator
from src.utils.ui import show

log = logging.getLogger(__name__)
router = Router(name="ai")

BASE = (
    "Sen 16-maktab o'quvchilari va o'qituvchilariga yordam beradigan aqlli yordamchisan. Javobni foydalanuvchi "
    "yozgan tilda ber (o'zbek, rus yoki ingliz). Oddiy matn bilan yoz, markdown belgilarini (**, #, `) ishlatma. "
    "Qisqa, aniq va maktab o'quvchisiga tushunarli bo'l. Mazmun xavfsiz va yoshga mos bo'lsin."
)
MODES = {
    "assistant": ("🤖 AI Assistant", "Savolingizni yozing.", BASE + " Umumiy savollarga javob ber."),
    "tutor": ("📚 AI Tutor", "Qaysi fan va mavzuni tushuntirib beray?",
              BASE + " Sen repetitorsan: mavzuni sodda tilda, misollar bilan, bosqichma-bosqich tushuntir."),
    "math": ("🧮 Math Solver", "Masalani yuboring (matn ko'rinishida).",
             BASE + " Matematik masalani bosqichma-bosqich yech, har qadamni izohla, oxirida javobni aniq yoz."),
    "essay": ("📝 Insho yordamchisi", "Insho mavzusini yozing (xohlasangiz til va hajmini ham).",
              BASE + " Berilgan mavzuda insho yoz. Til/hajm aytilmasa o'zbek tilida 150-200 so'z."),
    "grammar": ("📖 Grammar Checker", "Tekshiriladigan matnni yuboring.",
                BASE + " Matndagi imlo va grammatik xatolarni top, tuzatilgan variantni ber va xatolarni qisqa izohla."),
    "quizgen": ("🎯 Quiz Generator", "Mavzu va savollar sonini yozing (masalan: Fotosintez, 5 ta).",
                BASE + " Mavzu bo'yicha test tuz. Har bir savol alohida blok, bloklar orasida bo'sh qator. Variantlar "
                "A) B) C) D) shaklida, to'g'ri javob oldiga * qo'y. Boshqa hech narsa yozma."),
}


@router.callback_query(F.data == "ai:menu")
async def menu(cb: CallbackQuery, state: FSMContext, t: Translator) -> None:
    await state.clear()
    rows = grid([b(v[0], f"ai:mode:{k}") for k, v in MODES.items()], 2)
    rows.append([b("🌐 Smart Translator", "tr:menu")])
    rows.append(back_row(t))
    await show(cb, "🤖 <b>AI modullar</b>\n\nKerakli yordamchini tanlang 👇", kb(rows))


@router.callback_query(F.data.regexp(r"^ai:mode:\w+$"))
async def mode(cb: CallbackQuery, state: FSMContext, t: Translator) -> None:
    key = (cb.data or "").split(":")[2]
    if key not in MODES:
        await cb.answer()
        return
    await state.set_state(AiForm.chat)
    await state.update_data(mode=key)
    title, hint, _ = MODES[key]
    await show(cb, f"<b>{title}</b>\n\n{hint}\n\n<i>Chiqish uchun pastdagi tugma yoki /cancel.</i>", kb([[b("🚪 Chiqish", "ai:menu")]]))


async def _used_today(session: AsyncSession, user: User) -> int:
    start = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    return await session.scalar(select(func.count()).select_from(AiLog).where(AiLog.user_id == user.id, AiLog.created_at >= start)) or 0


def _chunks(text: str, size: int = 3800) -> list[str]:
    return [text[i : i + size] for i in range(0, len(text), size)] or [""]


@router.message(StateFilter(AiForm.chat), F.text)
async def chat(message: Message, state: FSMContext, session: AsyncSession, user: User, bot: Bot, t: Translator) -> None:
    key = (await state.get_data()).get("mode", "assistant")
    exit_kb = kb([[b("🚪 Chiqish", "ai:menu")]])
    if not is_admin_id(user) and await _used_today(session, user) >= settings.ai_daily_limit:
        await message.answer(f"⏳ Kunlik limit ({settings.ai_daily_limit} ta so'rov) tugadi. Ertaga qayta urinib ko'ring.", reply_markup=exit_kb)
        return
    prompt = (message.text or "").strip()[:3000]
    await bot.send_chat_action(message.chat.id, "typing")
    try:
        answer = await ask(MODES[key][2], prompt)
    except AINotConfigured:
        await message.answer(
            "⚙️ AI hali ulanmagan. Administrator <code>.env</code> fayliga <code>GEMINI_API_KEY</code> "
            "(yoki <code>ANTHROPIC_API_KEY</code> / <code>OPENAI_API_KEY</code>) qo'shishi kerak.\n\n"
            "🌐 Tarjimon kalitsiz ham ishlaydi.", reply_markup=exit_kb,
        )
        return
    except AIError as exc:
        log.warning("AI error: %s", exc)
        await message.answer("❌ AI xizmatida xatolik yuz berdi. Birozdan keyin qayta urinib ko'ring.", reply_markup=exit_kb)
        return
    session.add(AiLog(user_id=user.id, mode=key, prompt=prompt, response=answer[:4000]))
    parts = _chunks(escape(answer))
    for i, part in enumerate(parts):
        await message.answer(part, reply_markup=exit_kb if i == len(parts) - 1 else None)


# ---------- Tarjimon ----------
DIRECTIONS = [("uz", "en"), ("en", "uz"), ("uz", "ru"), ("ru", "uz"), ("en", "ru"), ("ru", "en"),
              ("auto", "uz"), ("auto", "en"), ("auto", "ru")]


@router.callback_query(F.data == "tr:menu")
async def tr_menu(cb: CallbackQuery, state: FSMContext, t: Translator) -> None:
    await state.clear()
    rows = grid([b(f"{LANG_LABELS[s]} → {LANG_LABELS[d]}", f"tr:d:{s}:{d}") for s, d in DIRECTIONS], 2)
    rows.append(back_row(t))
    await show(cb, "🌐 <b>Smart Translator</b>\n\nO'zbekcha ↔ English ↔ Русский.\nTarjima yo'nalishini tanlang 👇", kb(rows))


@router.callback_query(F.data.regexp(r"^tr:d:(uz|en|ru|auto):(uz|en|ru)$"))
async def tr_dir(cb: CallbackQuery, state: FSMContext) -> None:
    _, _, src, dst = (cb.data or "").split(":")
    await state.set_state(TrForm.text)
    await state.update_data(src=src, dst=dst)
    await show(
        cb, f"🌐 <b>{LANG_LABELS[src]} → {LANG_LABELS[dst]}</b>\n\nTarjima qilinadigan matnni yuboring. "
        "Ketma-ket bir nechta matn yuborishingiz mumkin.",
        kb([[b("🔄 Yo'nalishni o'zgartirish", "tr:menu")]]),
    )


@router.message(StateFilter(TrForm.text), F.text)
async def tr_do(message: Message, state: FSMContext, bot: Bot, t: Translator) -> None:
    data = await state.get_data()
    text = (message.text or "").strip()
    if len(text) > 3000:
        await message.answer("⚠️ Matn juda uzun (maks. 3000 belgi).")
        return
    await bot.send_chat_action(message.chat.id, "typing")
    markup = kb([[b("🔄 Yo'nalishni o'zgartirish", "tr:menu")], back_row(t)[0:1]])
    try:
        result, detected = await translate(text, data["dst"], data["src"])
    except TranslateError:
        await message.answer("❌ Tarjima xizmatiga ulanib bo'lmadi. Birozdan keyin qayta urinib ko'ring.", reply_markup=markup)
        return
    note = f"\n\n<i>Aniqlangan til: {LANG_LABELS.get(detected, detected)}</i>" if data["src"] == "auto" else ""
    await message.answer(f"🌐 {escape(result)}{note}", reply_markup=markup)
