"""LLM mijozi: Anthropic (Claude), OpenAI yoki Gemini. Kalitlardan bittasi yetarli."""
import aiohttp

from src.config import settings


class AIError(Exception):
    pass


class AINotConfigured(AIError):
    pass


TIMEOUT = aiohttp.ClientTimeout(total=60)


def provider() -> str | None:
    pref = settings.ai_provider.lower()
    keys = {"anthropic": settings.anthropic_api_key, "openai": settings.openai_api_key, "gemini": settings.gemini_api_key}
    if pref in keys and keys[pref]:
        return pref
    return next((name for name, key in keys.items() if key), None)


async def _post(url: str, headers: dict, payload: dict) -> dict:
    try:
        async with aiohttp.ClientSession(timeout=TIMEOUT) as http, http.post(url, headers=headers, json=payload) as r:
            data = await r.json(content_type=None)
            if r.status >= 400:
                raise AIError(f"HTTP {r.status}: {str(data)[:200]}")
            return data
    except aiohttp.ClientError as exc:
        raise AIError(f"Tarmoq xatosi: {exc}") from exc


async def ask(system: str, prompt: str) -> str:
    name = provider()
    if name is None:
        raise AINotConfigured("AI kaliti sozlanmagan")
    try:
        if name == "anthropic":
            data = await _post(
                "https://api.anthropic.com/v1/messages",
                {"x-api-key": settings.anthropic_api_key, "anthropic-version": "2023-06-01"},
                {"model": settings.anthropic_model, "max_tokens": 1500, "system": system,
                 "messages": [{"role": "user", "content": prompt}]},
            )
            return "".join(p.get("text", "") for p in data["content"]).strip()
        if name == "openai":
            data = await _post(
                "https://api.openai.com/v1/chat/completions",
                {"Authorization": f"Bearer {settings.openai_api_key}"},
                {"model": settings.openai_model, "max_tokens": 1500,
                 "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]},
            )
            return data["choices"][0]["message"]["content"].strip()
        data = await _post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent"
            f"?key={settings.gemini_api_key}",
            {},
            {"systemInstruction": {"parts": [{"text": system}]},
             "contents": [{"role": "user", "parts": [{"text": prompt}]}]},
        )
        return "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"]).strip()
    except (KeyError, IndexError, TypeError) as exc:
        raise AIError("AI javobi tushunarsiz formatda keldi") from exc
