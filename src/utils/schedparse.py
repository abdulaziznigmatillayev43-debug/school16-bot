DAY_ALIASES = {
    "dushanba": 0, "dush": 0, "du": 0, "seshanba": 1, "sesh": 1, "se": 1, "chorshanba": 2, "chor": 2, "ch": 2,
    "payshanba": 3, "pay": 3, "pa": 3, "juma": 4, "ju": 4, "shanba": 5, "shan": 5, "sh": 5,
    "понедельник": 0, "пн": 0, "вторник": 1, "вт": 1, "среда": 2, "ср": 2, "четверг": 3, "чт": 3,
    "пятница": 4, "пт": 4, "суббота": 5, "сб": 5,
    "monday": 0, "mon": 0, "tuesday": 1, "tue": 1, "wednesday": 2, "wed": 2, "thursday": 3, "thu": 3,
    "friday": 4, "fri": 4, "saturday": 5, "sat": 5,
}
WEEK_HELP = (
    "Butun haftani bitta xabarda yuboring: kun nomi alohida qatorda, ostida darslar.\n\n"
    "<code>Dushanba\n1. Matematika 08:30\n2. Ona tili 09:25\n\nSeshanba\n1. Fizika 08:30\n2. Tarix 09:25</code>\n\n"
    "Faqat yuborgan kunlaringiz o'zgaradi, qolganlariga tegilmaydi."
)


def weekday_of(token: str) -> int | None:
    return DAY_ALIASES.get(token.strip().rstrip(":").lower())


def parse_week(text: str) -> dict[int, str]:
    """{hafta_kuni: matn}. Xato bo'lsa ValueError (xabar bilan)."""
    result: dict[int, str] = {}
    current: int | None = None
    buf: list[str] = []

    def flush() -> None:
        if current is not None and buf:
            result[current] = "\n".join(buf)

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        wd = weekday_of(line)
        if wd is not None:
            flush()
            current, buf = wd, []
        else:
            if current is None:
                raise ValueError("Birinchi qator kun nomi bo'lishi kerak (masalan: Dushanba)")
            buf.append(line)
    flush()
    if not result:
        raise ValueError("Hech qanday kun topilmadi")
    return result
