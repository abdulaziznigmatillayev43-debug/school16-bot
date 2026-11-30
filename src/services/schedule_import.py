"""Excel (.xlsx) dan dars jadvalini o'qish, joylashtirish, shablon va eksport."""
import io
import re
from dataclasses import dataclass, field
from datetime import time

from openpyxl import Workbook, load_workbook
from sqlalchemy.ext.asyncio import AsyncSession

from src.models import SchoolClass
from src.services.schedule import get_week, set_day
from src.services.school import get_classes
from src.utils.common import WEEKDAYS
from src.utils.schedparse import weekday_of

MAX_BYTES = 5 * 1024 * 1024
MAX_SHEETS, MAX_ROWS, MAX_COLS = 60, 300, 30
SKIP_SHEETS = {"yo'riqnoma", "yoriqnoma", "info", "instruction", "инструкция"}
TIME_RE = re.compile(r"\d{1,2}[:.]\d{2}")


@dataclass
class ImportResult:
    classes: dict[str, dict[int, str]] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


@dataclass
class ImportSummary:
    created: list[str]
    touched: list[tuple[int, str]]
    days: int


def norm_class(name: str) -> str:
    """'9-A', '9 a', '9A sinf' -> '9a'."""
    s = re.sub(r"\b(sinf|класс|class)\b", "", name.lower())
    return re.sub(r"[\s\-_.]", "", s)


def clean(v: object) -> str:
    if v is None:
        return ""
    if isinstance(v, time):
        return v.strftime("%H:%M")
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return " ".join(str(v).split())[:100]


def _find_grid_header(rows: list[tuple]) -> tuple[int, dict[int, int]] | None:
    for i, row in enumerate(rows[:15]):
        cols = {}
        for c, v in enumerate(row):
            wd = weekday_of(clean(v)) if clean(v) else None
            if wd is not None and wd <= 5:
                cols[c] = wd
        if len(set(cols.values())) >= 2:
            return i, cols
    return None


def _parse_grid(rows: list[tuple], header: int, day_cols: dict[int, int]) -> dict[int, str]:
    first = min(day_cols)
    lines: dict[int, list[str]] = {}
    seq = 0
    for row in rows[header + 1 :]:
        cells = [clean(v) for v in row]
        if not any(c < len(cells) and cells[c] for c in day_cols):
            continue
        seq += 1
        meta = [m for m in cells[:first] if m]
        lesson_time = next((m for m in meta if TIME_RE.search(m)), "")
        number = next((re.match(r"\d{1,2}", m).group() for m in meta if re.match(r"\d{1,2}\b", m) and ":" not in m), str(seq))
        for c, wd in day_cols.items():
            subject = cells[c] if c < len(cells) else ""
            if subject:
                suffix = f" {lesson_time}" if lesson_time and lesson_time not in subject else ""
                lines.setdefault(wd, []).append(f"{number}. {subject}{suffix}")
    return {wd: "\n".join(v) for wd, v in lines.items()}


def _find_long_header(rows: list[tuple]) -> tuple[int, dict[str, int]] | None:
    for i, row in enumerate(rows[:15]):
        cols: dict[str, int] = {}
        for c, v in enumerate(row):
            h = clean(v).lower()
            if not h:
                continue
            if h.startswith(("sinf", "class", "класс")):
                cols["cls"] = c
            elif h.startswith(("kun", "day", "день")):
                cols["day"] = c
            elif h in {"№", "raqam", "tartib", "dars raqami", "dars №", "#"} or h.startswith(("raqam", "tartib")):
                cols["num"] = c
            elif h.startswith(("vaqt", "soat", "time", "время")):
                cols["time"] = c
            elif h.startswith(("fan", "predmet", "subject", "предмет")) or h == "dars":
                cols["subj"] = c
        if {"cls", "day", "subj"} <= cols.keys():
            return i, cols
    return None


def _parse_long(rows: list[tuple], header: int, cols: dict[str, int]) -> dict[str, dict[int, str]]:
    def get(cells: list[str], key: str) -> str:
        idx = cols.get(key)
        return cells[idx] if idx is not None and idx < len(cells) else ""

    bucket: dict[str, dict[int, list[tuple[int, int, str, str, str]]]] = {}
    for seq, row in enumerate(rows[header + 1 :]):
        cells = [clean(v) for v in row]
        cls, subj = get(cells, "cls"), get(cells, "subj")
        wd = weekday_of(get(cells, "day")) if get(cells, "day") else None
        if not cls or not subj or wd is None or wd > 5:
            continue
        num = get(cells, "num")
        key = int(num) if num.isdigit() else 999
        bucket.setdefault(cls, {}).setdefault(wd, []).append((key, seq, num, subj, get(cells, "time")))
    result: dict[str, dict[int, str]] = {}
    for cls, days in bucket.items():
        for wd, items in days.items():
            items.sort(key=lambda x: (x[0], x[1]))
            lines = [f"{num or i}. {subj}" + (f" {tm}" if tm else "") for i, (_, _, num, subj, tm) in enumerate(items, 1)]
            result.setdefault(cls[:20], {})[wd] = "\n".join(lines)
    return result


def parse_workbook(data: bytes) -> ImportResult:
    """Excel baytlarini o'qiydi. Tuzilma tanilmasa yoki fayl buzuq bo'lsa ValueError."""
    if len(data) > MAX_BYTES:
        raise ValueError("Fayl juda katta (maks. 5 MB)")
    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:
        raise ValueError("Fayl .xlsx formatida emas yoki buzilgan") from exc
    result = ImportResult()
    for ws in wb.worksheets[:MAX_SHEETS]:
        title = ws.title.strip()
        if title.lower() in SKIP_SHEETS:
            continue
        rows = list(ws.iter_rows(values_only=True, max_row=MAX_ROWS, max_col=MAX_COLS))
        grid = _find_grid_header(rows)
        if grid:
            days = _parse_grid(rows, *grid)
            if days:
                result.classes.setdefault(title[:20], {}).update(days)
            else:
                result.warnings.append(f"«{title}» varag'ida darslar topilmadi")
            continue
        long = _find_long_header(rows)
        if long:
            parsed = _parse_long(rows, *long)
            for cls, days in parsed.items():
                result.classes.setdefault(cls, {}).update(days)
            if not parsed:
                result.warnings.append(f"«{title}» varag'ida darslar topilmadi")
            continue
        result.warnings.append(f"«{title}» varag'i tanilmadi (o'tkazib yuborildi)")
    if not result.classes:
        raise ValueError("Fayldan jadval topilmadi. Shablonni yuklab olib, shu ko'rinishda to'ldiring.")
    return result


async def apply_import(session: AsyncSession, classes: dict[str, dict[int, str]], replace: bool) -> ImportSummary:
    existing = {norm_class(c.name): c for c in await get_classes(session)}
    created: list[str] = []
    touched: dict[int, str] = {}
    days_total = 0
    for name, days in classes.items():
        cls = existing.get(norm_class(name))
        if cls is None:
            cls = SchoolClass(name=name[:20])
            session.add(cls)
            await session.flush()
            existing[norm_class(name)] = cls
            created.append(cls.name)
        for wd, text in days.items():
            await set_day(session, cls.id, wd, text)
            days_total += 1
        if replace:
            for wd in range(6):
                if wd not in days:
                    await set_day(session, cls.id, wd, None)
        touched[cls.id] = cls.name
    return ImportSummary(created, list(touched.items()), days_total)


# ---------------- shablon va eksport ----------------
HEADER = ["№", *WEEKDAYS[:6]]


def _sheet_name(name: str) -> str:
    return re.sub(r"[\[\]:*?/\\]", "-", name)[:31] or "Sinf"


def _write_grid(ws, week: dict[int, str]) -> None:  # noqa: ANN001
    ws.append(HEADER)
    split = {wd: [re.sub(r"^\s*\d+\s*[.)]\s*", "", ln) for ln in text.splitlines() if ln.strip()] for wd, text in week.items()}
    for i in range(max((len(v) for v in split.values()), default=0)):
        ws.append([i + 1, *[split.get(wd, [])[i] if i < len(split.get(wd, [])) else "" for wd in range(6)]])
    ws.column_dimensions["A"].width = 5
    for col in "BCDEFG":
        ws.column_dimensions[col].width = 22


def build_template() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "9-A"
    _write_grid(ws, {0: "1. Matematika 08:30\n2. Ona tili 09:25\n3. Fizika 10:20", 1: "1. Tarix 08:30\n2. Algebra 09:25",
                     2: "1. Biologiya 08:30", 3: "1. Kimyo 08:30\n2. Ingliz tili 09:25", 4: "1. Geometriya 08:30", 5: ""})
    ws2 = wb.create_sheet("9-B")
    _write_grid(ws2, {0: "1. Fizika 08:30\n2. Matematika 09:25"})
    info = wb.create_sheet("Yo'riqnoma")
    for line in [
        "Har bir sinf uchun ALOHIDA varaq yarating, varaq nomi = sinf nomi (masalan 9-A).",
        "Birinchi qatorda kunlar (Dushanba ... Shanba), pastda har qatorda bitta dars.",
        "Birinchi ustun (№) dars raqami. Vaqtni fan yoniga yozishingiz mumkin (Matematika 08:30).",
        "Bo'sh katak = shu kunda dars yo'q. Yangi sinf nomi bo'lsa, bot uni o'zi yaratadi.",
        "Tayyor faylni botga yuboring: bot tahlil qilib, tasdiqlashni so'raydi.",
    ]:
        info.append([line])
    info.column_dimensions["A"].width = 100
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


async def build_export(session: AsyncSession) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    classes = await get_classes(session)
    if not classes:
        _write_grid(wb.create_sheet("9-A"), {})
    used: set[str] = set()
    for c in classes:
        name = _sheet_name(c.name)
        while name in used:
            name = name[:28] + "_" + str(len(used))
        used.add(name)
        _write_grid(wb.create_sheet(name), await get_week(session, c.id))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
