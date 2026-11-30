"""Soxta Telegram sessiyasi: haqiqiy handlerlar + SQLite, tarmoqsiz."""
from datetime import datetime

from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import TelegramMethod
from aiogram.types import Chat, File, Message, Update
from aiogram.types import User as TgUser

from src.bot.factory import build_dispatcher

TRUE_METHODS = {"AnswerCallbackQuery", "SendChatAction", "DeleteMessage", "EditMessageReplyMarkup"}


class FakeSession(BaseSession):
    def __init__(self) -> None:
        super().__init__()
        self.calls: list[TelegramMethod] = []
        self.files: dict[str, bytes] = {}

    async def close(self) -> None: ...

    async def stream_content(self, url, headers=None, timeout=30, chunk_size=65536, raise_for_status=True):
        yield self.files.get(url.rsplit("/", 1)[-1], b"")

    async def make_request(self, bot, method, timeout=None):
        self.calls.append(method)
        name = type(method).__name__
        if name in TRUE_METHODS:
            return True
        if name == "GetFile":
            return File(file_id=method.file_id, file_unique_id="u", file_path=method.file_id)
        if name == "GetMe":
            return TgUser(id=99, is_bot=True, first_name="bot", username="school16_test_bot")
        return Message(message_id=1, date=datetime.now(), chat=Chat(id=1, type="private"), text="ok")


def tg_user(uid: int) -> dict:
    return {"id": uid, "is_bot": False, "first_name": f"User{uid}", "language_code": "uz"}


_DP = None


def shared_dispatcher():
    """Routerlar modul darajasida, shuning uchun jarayonda bitta Dispatcher yetarli."""
    global _DP
    if _DP is None:
        _DP = build_dispatcher(None)
    return _DP


class Harness:
    def __init__(self) -> None:
        self.session = FakeSession()
        self.bot = Bot("123456:TESTTOKEN", session=self.session)
        self.dp = shared_dispatcher()
        self.n = 0

    async def _feed(self, payload: dict) -> None:
        self.n += 1
        payload["update_id"] = self.n
        await self.dp.feed_update(self.bot, Update.model_validate(payload, context={"bot": self.bot}))

    async def msg(self, uid: int, text: str | None = None, **extra) -> None:
        m = {"message_id": self.n + 1, "date": 1700000000, "chat": {"id": uid, "type": "private"},
             "from": tg_user(uid), **extra}
        if text is not None:
            m["text"] = text
            if text.startswith("/"):
                m["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
        await self._feed({"message": m})

    async def doc(self, uid: int, name: str = "a.pdf", content: bytes | None = None, size: int | None = None) -> None:
        file_id = f"FILE_{name}"
        if content is not None:
            self.session.files[file_id] = content
        document = {"file_id": file_id, "file_unique_id": "u", "file_name": name}
        if size is not None:
            document["file_size"] = size
        await self.msg(uid, document=document)

    async def click(self, uid: int, data: str) -> None:
        bot_msg = {"message_id": 1, "date": 1700000000, "chat": {"id": uid, "type": "private"},
                   "from": {"id": 99, "is_bot": True, "first_name": "bot"}, "text": "menu"}
        await self._feed({"callback_query": {"id": str(self.n + 1), "from": tg_user(uid), "chat_instance": "x",
                                             "data": data, "message": bot_msg}})

    # --- tekshiruv yordamchilari ---
    def clear(self) -> None:
        self.session.calls.clear()

    def texts(self) -> list[str]:
        return [getattr(c, "text", None) or getattr(c, "caption", None) or "" for c in self.session.calls]

    def has(self, needle: str) -> bool:
        return any(needle in t for t in self.texts())

    def alerts(self) -> list[str]:
        return [c.text or "" for c in self.session.calls if type(c).__name__ == "AnswerCallbackQuery" and c.show_alert]

    def sent_to(self, chat_id: int) -> list[str]:
        return [getattr(c, "text", "") or "" for c in self.session.calls
                if type(c).__name__ == "SendMessage" and c.chat_id == chat_id]

    def buttons(self) -> list[str]:
        out = []
        for c in self.session.calls:
            markup = getattr(c, "reply_markup", None)
            for row in getattr(markup, "inline_keyboard", []) or []:
                out += [b.callback_data for b in row if b.callback_data]
        return out
