from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from src.models.enums import Role, TicketKind
from src.utils.i18n import LANGS, Translator

# (tugma matni, callback_data)
STUDENT = [
    ("🪪 Shaxsiy Kabinet", "cab:open"),
    ("📚 Dars Jadvali", "sch:view"), ("📝 Uy Vazifalari", "hw:view"), ("📢 Yangiliklar", "news:list"),
    ("📅 Tadbirlar", "ev:list:event"), ("📖 Kutubxona", "lib:menu"), ("🏆 Reyting", "rate:top"),
    ("🎓 Olimpiadalar", "ol:list"), ("📊 Baholar", "gr:my"), ("📈 Statistika", "st:my"),
    ("🤖 AI Tutor", "ai:mode:tutor"), ("🌐 Tarjimon", "tr:menu"), ("🧮 Math Solver", "ai:mode:math"),
    ("📝 Testlar", "qz:list"), ("🗳 So'rovnomalar", "poll:list"), ("🤖 AI Modullar", "ai:menu"),
    ("🔔 Bildirishnomalar", "nt:list"), ("🆘 Yordam Markazi", "ticket:menu"), ("⚙️ Profil", "profile:menu"),
]
TEACHER = [
    ("✍️ Uy Vazifa Joylash", "hw:new"), ("📢 E'lon Berish", "news:tnew"), ("📚 Material Yuklash", "lib:upload"),
    ("📊 Davomat Kiritish", "att:start"), ("📝 Test Yaratish", "qz:new"), ("✅ Baholash", "gr:new"),
    ("📅 Dars Jadvali", "sch:view"), ("👨‍🎓 O'quvchilar Ro'yxati", "cls:students"),
    ("📈 Sinf Statistikasi", "cls:stats"), ("🏆 Faol O'quvchilar", "rate:top"), ("📖 Kutubxona", "lib:menu"),
    ("📢 Yangiliklar", "news:list"), ("📝 Mening Testlarim", "qz:mine"), ("🗳 So'rovnomalar", "poll:list"),
    ("📜 Sertifikat Berish", "cert:new"), ("🌐 Tarjimon", "tr:menu"), ("🤖 AI Modullar", "ai:menu"),
    ("⚙️ Profil", "profile:menu"),
]
PARENT = [
    ("🪪 Shaxsiy Kabinet", "cab:open"),
    ("📊 Farzand Davomati", "att:view"), ("📚 Uy Vazifalari", "hw:view"), ("📈 O'zlashtirish", "gr:my"),
    ("📢 Yangiliklar", "news:list"), ("📅 Yig'ilishlar", "ev:list:meeting"), ("🎓 Yutuqlar", "rate:my"),
    ("💬 O'qituvchi Bilan Aloqa", "msg:teachers"), ("🔔 Bildirishnomalar", "nt:list"),
    ("📚 Dars Jadvali", "sch:view"), ("🗳 So'rovnomalar", "poll:list"), ("🌐 Tarjimon", "tr:menu"),
    ("🆘 Yordam Markazi", "ticket:menu"), ("⚙️ Profil", "profile:menu"),
]
ADMIN = [
    ("📊 Statistika", "admin:stats"), ("📈 Analytics", "admin:analytics"), ("📢 Yangiliklar", "admin:news"),
    ("📅 Tadbirlar", "admin:events"), ("🗓 Dars Jadvali", "admin:sch"), ("🏫 Sinflar", "admin:classes"),
    ("📘 Fanlar", "admin:subjects"), ("👥 Foydalanuvchilar", "admin:users"),
    ("👩‍🏫 O'qituvchilarni Tasdiqlash", "admin:teachers"), ("🎫 Murojaatlar", "admin:tickets"),
    ("📖 Kutubxona", "lib:menu"), ("🎓 Olimpiadalar", "ol:list"), ("🗳 So'rovnomalar", "poll:list"),
    ("📝 Testlar", "qz:mine"), ("🤖 AI Modullar", "admin:ai"), ("🌐 Tarjimon", "tr:menu"),
    ("📜 Sertifikat Berish", "cert:new"), ("💾 Backup", "admin:backup"), ("⚙️ Profil", "profile:menu"),
]
MENUS = {Role.STUDENT: STUDENT, Role.TEACHER: TEACHER, Role.PARENT: PARENT, Role.ADMIN: ADMIN}


def btn(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def _rows(buttons: list[InlineKeyboardButton], size: int = 2) -> list[list[InlineKeyboardButton]]:
    return [buttons[i : i + size] for i in range(0, len(buttons), size)]


def role_keyboard(t: Translator) -> InlineKeyboardMarkup:
    rows = _rows([
        btn(t("btn_student"), "role:student"), btn(t("btn_teacher"), "role:teacher"),
        btn(t("btn_parent"), "role:parent"), btn(t("btn_admin"), "role:admin"),
    ])
    rows.append([btn("🌐 Tarjimon", "tr:menu"), btn(t("btn_lang"), "lang:menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def panel_keyboard(role: str, t: Translator) -> InlineKeyboardMarkup:
    rows = _rows([btn(label, data) for label, data in MENUS[Role(role)]])
    rows.append([btn(t("home"), "nav:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def back_keyboard(t: Translator, target: str = "nav:panel") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[btn(t("back"), target)]])


def language_keyboard(t: Translator) -> InlineKeyboardMarkup:
    rows = [[btn(name, f"lang:set:{code}")] for code, name in LANGS.items()]
    rows.append([btn(t("back"), "nav:panel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def ticket_menu_keyboard(t: Translator) -> InlineKeyboardMarkup:
    rows = [[btn(t(f"tk_{kind.value}"), f"ticket:new:{kind.value}")] for kind in TicketKind]
    rows.append([btn(t("tk_track"), "ticket:track")])
    rows.append([btn(t("back"), "nav:panel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
