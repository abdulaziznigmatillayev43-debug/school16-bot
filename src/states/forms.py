from aiogram.fsm.state import State, StatesGroup


class NewsForm(StatesGroup):
    title = State()
    body = State()
    media = State()


class TicketForm(StatesGroup):
    text = State()
    tracking = State()


class AdminReply(StatesGroup):
    text = State()


class HwForm(StatesGroup):
    text = State()
    due = State()


class AttForm(StatesGroup):
    marking = State()


class RateForm(StatesGroup):
    reason = State()


class QuizForm(StatesGroup):
    title = State()
    body = State()
    taking = State()


class LibForm(StatesGroup):
    file = State()
    title = State()
    subject = State()
    search = State()


class OlForm(StatesGroup):
    cert = State()
    title = State()
    desc = State()
    date = State()
    result = State()


class EventForm(StatesGroup):
    title = State()
    body = State()
    date = State()


class PollForm(StatesGroup):
    question = State()
    options = State()


class ParForm(StatesGroup):
    code = State()


class MsgForm(StatesGroup):
    text = State()


class AiForm(StatesGroup):
    chat = State()


class TrForm(StatesGroup):
    text = State()


class SchForm(StatesGroup):
    text = State()
    week = State()
    change = State()


class SchImport(StatesGroup):
    file = State()
    confirm = State()


class NewsEdit(StatesGroup):
    value = State()


class PostTime(StatesGroup):
    when = State()


class NameForm(StatesGroup):
    name = State()


class UserSearch(StatesGroup):
    query = State()


class TwoFA(StatesGroup):
    login = State()
    confirm = State()
    disable = State()


class CabForm(StatesGroup):
    new_login = State()
    new_pass = State()
    login = State()
    password = State()
    change = State()


class CertForm(StatesGroup):
    title = State()
    self_file = State()
    self_title = State()
