"""Tarjimon: Google Translate (kalitsiz) -> zaxira sifatida AI."""
import aiohttp

from src.ai.client import AIError, ask, provider

LANG_LABELS = {"uz": "O'zbekcha", "ru": "Русский", "en": "English", "auto": "Avto"}
LANG_FULL = {"uz": "Uzbek", "ru": "Russian", "en": "English"}
URL = "https://translate.googleapis.com/translate_a/single"


class TranslateError(Exception):
    pass


async def _google(text: str, source: str, target: str) -> tuple[str, str]:
    params = {"client": "gtx", "sl": source, "tl": target, "dt": "t"}
    timeout = aiohttp.ClientTimeout(total=20)
    async with aiohttp.ClientSession(timeout=timeout) as http, http.post(URL, params=params, data={"q": text}) as r:
        if r.status != 200:
            raise TranslateError(f"HTTP {r.status}")
        data = await r.json(content_type=None)
    translated = "".join(seg[0] for seg in data[0] if seg and seg[0])
    detected = data[2] if len(data) > 2 and isinstance(data[2], str) else source
    if not translated:
        raise TranslateError("bo'sh javob")
    return translated, detected


async def translate(text: str, target: str, source: str = "auto") -> tuple[str, str]:
    """(tarjima, aniqlangan_til) qaytaradi."""
    try:
        return await _google(text, source, target)
    except (aiohttp.ClientError, TranslateError, KeyError, IndexError, TypeError, ValueError) as exc:
        if provider() is None:
            raise TranslateError("Tarjima xizmatiga ulanib bo'lmadi") from exc
    try:
        out = await ask(
            "You are a professional translator. Output ONLY the translation, nothing else.",
            f"Translate to {LANG_FULL[target]}:\n\n{text}",
        )
        return out, source
    except AIError as exc:
        raise TranslateError("Tarjima xizmatiga ulanib bo'lmadi") from exc
