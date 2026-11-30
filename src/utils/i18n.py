from collections.abc import Callable

LANGS = {"uz": "🇺🇿 O'zbekcha", "ru": "🇷🇺 Русский", "en": "🇬🇧 English"}
Translator = Callable[..., str]

TEXTS: dict[str, dict[str, str]] = {
    "uz": {
        "welcome": (
            "🏫 <b>16-MAKTAB</b>\n\nAssalomu alaykum!\n\n"
            "16-maktabning aqlli boshqaruv tizimiga xush kelibsiz.\n\n"
            "📚 Ta'lim  •  📊 Statistika  •  🎓 Yutuqlar\n"
            "🤖 AI Yordamchi  •  📢 Yangiliklar\n\n"
            "Kerakli bo'limni tanlang 👇"
        ),
        "btn_student": "👨‍🎓 O'quvchi",
        "btn_teacher": "👩‍🏫 O'qituvchi",
        "btn_parent": "👨‍👩‍👧 Ota-ona",
        "btn_admin": "🔐 Administrator",
        "btn_lang": "🌍 Til / Language",
        "panel_student": "👨‍🎓 <b>O'QUVCHI PANELI</b>\n🏠 Bosh sahifa › O'quvchi\n\nBo'limni tanlang 👇",
        "panel_teacher": "👩‍🏫 <b>O'QITUVCHI PANELI</b>\n🏠 Bosh sahifa › O'qituvchi\n\nBo'limni tanlang 👇",
        "panel_parent": "👨‍👩‍👧 <b>OTA-ONA PANELI</b>\n🏠 Bosh sahifa › Ota-ona\n\nBo'limni tanlang 👇",
        "panel_admin": "🔐 <b>ADMIN PANEL</b>\n🏠 Bosh sahifa › Administrator\n\nBo'limni tanlang 👇",
        "teacher_pending": "⏳ <i>Akkauntingiz administrator tomonidan tasdiqlanishi kutilmoqda.</i>",
        "back": "⬅️ Orqaga",
        "home": "🏠 Bosh sahifa",
        "no_access": "⛔ Sizda bu bo'limga ruxsat yo'q.",
        "coming_soon": "🚧 Bu bo'lim tez orada ishga tushadi.",
        "cancelled": "↩️ Bekor qilindi.",
        "news_title": "📢 <b>Yangiliklar</b>",
        "news_empty": "Hozircha yangilik yo'q.",
        "ticket_menu": "🎫 <b>Murojaatlar</b>\n\nMurojaat turini tanlang 👇",
        "tk_director": "🏛 Direktorga murojaat",
        "tk_admin": "📞 Admin bilan aloqa",
        "tk_suggestion": "💡 Taklif yuborish",
        "tk_complaint": "⚠️ Shikoyat yuborish",
        "tk_track": "🔎 Kuzatish (Tracking ID)",
        "ticket_prompt": "✍️ Murojaat matnini yuboring.\n(Bekor qilish: /cancel)",
        "ticket_saved": "✅ Murojaatingiz qabul qilindi.\n\n🆔 Tracking ID: <code>{tid}</code>",
        "ticket_track_prompt": "🔎 Tracking ID ni yuboring.\n(Bekor qilish: /cancel)",
        "ticket_not_found": "❌ Bunday murojaat topilmadi.",
        "ticket_status": "🆔 <code>{tid}</code>\n📌 Turi: {kind}\n📍 Holat: {status}",
        "status_open": "🟡 Ko'rib chiqilmoqda",
        "status_closed": "🟢 Yopilgan",
        "too_long": "⚠️ Matn juda uzun (maksimum {n} belgi). Qisqaroq yuboring.",
        "lang_menu": "🌍 <b>Tilni tanlang</b>",
        "lang_changed": "✅ Til o'zgartirildi.",
    },
    "ru": {
        "welcome": (
            "🏫 <b>ШКОЛА №16</b>\n\nЗдравствуйте!\n\n"
            "Добро пожаловать в умную систему управления школой №16.\n\n"
            "📚 Обучение  •  📊 Статистика  •  🎓 Достижения\n"
            "🤖 AI-помощник  •  📢 Новости\n\n"
            "Выберите нужный раздел 👇"
        ),
        "btn_student": "👨‍🎓 Ученик",
        "btn_teacher": "👩‍🏫 Учитель",
        "btn_parent": "👨‍👩‍👧 Родитель",
        "btn_admin": "🔐 Администратор",
        "btn_lang": "🌍 Til / Language",
        "panel_student": "👨‍🎓 <b>ПАНЕЛЬ УЧЕНИКА</b>\n🏠 Главная › Ученик\n\nВыберите раздел 👇",
        "panel_teacher": "👩‍🏫 <b>ПАНЕЛЬ УЧИТЕЛЯ</b>\n🏠 Главная › Учитель\n\nВыберите раздел 👇",
        "panel_parent": "👨‍👩‍👧 <b>ПАНЕЛЬ РОДИТЕЛЯ</b>\n🏠 Главная › Родитель\n\nВыберите раздел 👇",
        "panel_admin": "🔐 <b>ПАНЕЛЬ АДМИНИСТРАТОРА</b>\n🏠 Главная › Администратор\n\nВыберите раздел 👇",
        "teacher_pending": "⏳ <i>Ваш аккаунт ожидает подтверждения администратором.</i>",
        "back": "⬅️ Назад",
        "home": "🏠 Главная",
        "no_access": "⛔ У вас нет доступа к этому разделу.",
        "coming_soon": "🚧 Этот раздел скоро заработает.",
        "cancelled": "↩️ Отменено.",
        "news_title": "📢 <b>Новости</b>",
        "news_empty": "Пока новостей нет.",
        "ticket_menu": "🎫 <b>Обращения</b>\n\nВыберите тип обращения 👇",
        "tk_director": "🏛 Обращение к директору",
        "tk_admin": "📞 Связь с админом",
        "tk_suggestion": "💡 Предложение",
        "tk_complaint": "⚠️ Жалоба",
        "tk_track": "🔎 Отследить (Tracking ID)",
        "ticket_prompt": "✍️ Отправьте текст обращения.\n(Отмена: /cancel)",
        "ticket_saved": "✅ Ваше обращение принято.\n\n🆔 Tracking ID: <code>{tid}</code>",
        "ticket_track_prompt": "🔎 Отправьте Tracking ID.\n(Отмена: /cancel)",
        "ticket_not_found": "❌ Обращение не найдено.",
        "ticket_status": "🆔 <code>{tid}</code>\n📌 Тип: {kind}\n📍 Статус: {status}",
        "status_open": "🟡 На рассмотрении",
        "status_closed": "🟢 Закрыто",
        "too_long": "⚠️ Слишком длинный текст (максимум {n} символов).",
        "lang_menu": "🌍 <b>Выберите язык</b>",
        "lang_changed": "✅ Язык изменён.",
    },
    "en": {
        "welcome": (
            "🏫 <b>SCHOOL №16</b>\n\nHello!\n\n"
            "Welcome to the smart management system of school №16.\n\n"
            "📚 Education  •  📊 Statistics  •  🎓 Achievements\n"
            "🤖 AI Assistant  •  📢 News\n\n"
            "Choose a section 👇"
        ),
        "btn_student": "👨‍🎓 Student",
        "btn_teacher": "👩‍🏫 Teacher",
        "btn_parent": "👨‍👩‍👧 Parent",
        "btn_admin": "🔐 Administrator",
        "btn_lang": "🌍 Til / Language",
        "panel_student": "👨‍🎓 <b>STUDENT PANEL</b>\n🏠 Home › Student\n\nChoose a section 👇",
        "panel_teacher": "👩‍🏫 <b>TEACHER PANEL</b>\n🏠 Home › Teacher\n\nChoose a section 👇",
        "panel_parent": "👨‍👩‍👧 <b>PARENT PANEL</b>\n🏠 Home › Parent\n\nChoose a section 👇",
        "panel_admin": "🔐 <b>ADMIN PANEL</b>\n🏠 Home › Administrator\n\nChoose a section 👇",
        "teacher_pending": "⏳ <i>Your account is waiting for administrator approval.</i>",
        "back": "⬅️ Back",
        "home": "🏠 Home",
        "no_access": "⛔ You do not have access to this section.",
        "coming_soon": "🚧 This section is coming soon.",
        "cancelled": "↩️ Cancelled.",
        "news_title": "📢 <b>News</b>",
        "news_empty": "No news yet.",
        "ticket_menu": "🎫 <b>Appeals</b>\n\nChoose appeal type 👇",
        "tk_director": "🏛 Appeal to the director",
        "tk_admin": "📞 Contact admin",
        "tk_suggestion": "💡 Suggestion",
        "tk_complaint": "⚠️ Complaint",
        "tk_track": "🔎 Track (Tracking ID)",
        "ticket_prompt": "✍️ Send the text of your appeal.\n(Cancel: /cancel)",
        "ticket_saved": "✅ Your appeal has been received.\n\n🆔 Tracking ID: <code>{tid}</code>",
        "ticket_track_prompt": "🔎 Send the Tracking ID.\n(Cancel: /cancel)",
        "ticket_not_found": "❌ Appeal not found.",
        "ticket_status": "🆔 <code>{tid}</code>\n📌 Type: {kind}\n📍 Status: {status}",
        "status_open": "🟡 Under review",
        "status_closed": "🟢 Closed",
        "too_long": "⚠️ Text is too long (max {n} characters).",
        "lang_menu": "🌍 <b>Choose a language</b>",
        "lang_changed": "✅ Language changed.",
    },
}


def translate(key: str, lang: str = "uz", **kwargs: object) -> str:
    text = TEXTS.get(lang, TEXTS["uz"]).get(key) or TEXTS["uz"][key]
    return text.format(**kwargs) if kwargs else text


def make_translator(lang: str) -> Translator:
    def t(key: str, **kwargs: object) -> str:
        return translate(key, lang, **kwargs)

    return t
