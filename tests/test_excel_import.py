"""Excel'dan dars jadvali: turli ko'rinishlar, tasdiqlash oqimi va xavfsizlik."""
import asyncio
import io

import pytest
from openpyxl import Workbook
from sqlalchemy import select

from src.database.base import Base
from src.database.session import SessionLocal, engine
from src.models import Schedule, SchoolClass
from src.services.schedule_import import build_export, build_template, norm_class, parse_workbook
from tests.harness import Harness

ADMIN, STUDENT = 5, 7


def xlsx(build) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    build(wb)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_norm_class():
    assert norm_class("9-A") == norm_class("9 a") == norm_class("9A sinf") == "9a"


def test_grid_with_number_and_time_columns():
    def build(wb):
        ws = wb.create_sheet("9-A")
        ws.append(["№", "Vaqt", "Dushanba", "Seshanba", "Chorshanba"])
        ws.append([1, "08:30", "Matematika", "Fizika", None])
        ws.append([2, "09:25", "Ona tili", None, "Tarix"])
        ws.append([None, None, None, None, None])
        ws.append([3, "10:20", "Kimyo", "Algebra", "Biologiya"])
        ws.append(["", "", "", "", ""])

    r = parse_workbook(xlsx(build))
    assert r.classes["9-A"][0] == "1. Matematika 08:30\n2. Ona tili 09:25\n3. Kimyo 10:20"
    assert r.classes["9-A"][1] == "1. Fizika 08:30\n3. Algebra 10:20"
    assert r.classes["9-A"][2] == "2. Tarix 09:25\n3. Biologiya 10:20"


def test_grid_russian_headers_and_sunday_ignored():
    def build(wb):
        ws = wb.create_sheet("10-Б")
        ws.append(["Урок", "Понедельник", "Вторник", "Воскресенье"])
        ws.append([1, "Алгебра", "Физика", "Отдых"])

    r = parse_workbook(xlsx(build))
    assert set(r.classes["10-Б"]) == {0, 1}


def test_long_format_multiple_classes_one_sheet():
    def build(wb):
        ws = wb.create_sheet("Jadval")
        ws.append(["Sinf", "Kun", "№", "Fan", "Vaqt"])
        ws.append(["9-A", "Dushanba", 2, "Ona tili", "09:25"])
        ws.append(["9-A", "Dushanba", 1, "Matematika", "08:30"])
        ws.append(["9-B", "Juma", 1, "Fizika", None])
        ws.append(["9-B", "Yakshanba", 1, "Dam", None])  # yakshanba o'tkazib yuboriladi

    r = parse_workbook(xlsx(build))
    assert r.classes["9-A"][0] == "1. Matematika 08:30\n2. Ona tili 09:25"
    assert r.classes["9-B"] == {4: "1. Fizika"}


def test_unknown_sheet_warns_and_instruction_sheet_skipped():
    def build(wb):
        ws = wb.create_sheet("5-A")
        ws.append(["", "Dushanba", "Seshanba"])
        ws.append([1, "Mat", "Fiz"])
        wb.create_sheet("Eslatmalar").append(["bu jadval emas"])
        wb.create_sheet("Yo'riqnoma").append(["matn"])

    r = parse_workbook(xlsx(build))
    assert list(r.classes) == ["5-A"]
    assert len(r.warnings) == 1 and "Eslatmalar" in r.warnings[0]


@pytest.mark.parametrize("data", [b"bu excel emas", b"", b"PK\x03\x04buzuq"])
def test_corrupt_files_rejected(data):
    with pytest.raises(ValueError):
        parse_workbook(data)


def test_no_schedule_found():
    def build(wb):
        wb.create_sheet("A").append(["salom"])

    with pytest.raises(ValueError):
        parse_workbook(xlsx(build))


def test_template_parses_back():
    r = parse_workbook(build_template())
    assert set(r.classes) == {"9-A", "9-B"}
    assert r.classes["9-A"][0].startswith("1. Matematika 08:30")


async def rows(model, *conds):
    async with SessionLocal() as s:
        return (await s.scalars(select(model).where(*conds))).all()


def test_import_flow():
    async def run():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        h = Harness()
        await h.msg(ADMIN, "/start")
        await h.click(ADMIN, "role:admin")
        await h.click(ADMIN, "admin:cnew")
        await h.msg(ADMIN, "9-A")  # 9-B va 10-A Excel'dan yaratiladi
        await h.msg(STUDENT, "/start")
        await h.click(STUDENT, "role:student")
        a = (await rows(SchoolClass, SchoolClass.name == "9-A"))[0].id
        await h.click(STUDENT, f"profile:setclass:{a}")

        # shablon va joriy jadval yuklab olinadi
        await h.click(ADMIN, "admin:schxl_tpl")
        await h.click(ADMIN, "admin:schxl_exp")
        assert sum(type(c).__name__ == "SendDocument" for c in h.session.calls) == 2

        def build(wb):
            ws = wb.create_sheet("9 a")  # mavjud "9-A" ga mos kelishi kerak
            ws.append(["№", "Dushanba", "Seshanba"])
            ws.append([1, "Matematika 08:30", "Fizika 08:30"])
            ws2 = wb.create_sheet("10-A")
            ws2.append(["№", "Dushanba", "Juma"])
            ws2.append([1, "Tarix 08:30", "Kimyo 08:30"])
            ws2.append([2, "Ona tili 09:25", ""])

        # xlsx istalgan vaqtda (holatsiz) yuboriladi -> tahlil
        h.clear()
        await h.doc(ADMIN, "jadval.xlsx", xlsx(build))
        assert h.has("tahlil qilindi") and h.has("10-A") and h.has("🆕")
        assert "admin:xl_apply:merge" in h.buttons()
        assert not await rows(Schedule)  # tasdiqdan oldin hech narsa yozilmaydi

        h.clear()
        await h.click(ADMIN, "admin:xl_apply:merge")
        await asyncio.sleep(0.2)
        assert h.has("Tayyor") and h.has("Yangi sinflar")
        classes = {c.name: c.id for c in await rows(SchoolClass)}
        assert set(classes) == {"9-A", "10-A"}  # "9 a" ikkinchi marta yaratilmadi
        a_days = {r.weekday: r.text for r in await rows(Schedule, Schedule.class_id == classes["9-A"])}
        assert a_days == {0: "1. Matematika 08:30", 1: "1. Fizika 08:30"}
        t10 = {r.weekday: r.text for r in await rows(Schedule, Schedule.class_id == classes["10-A"])}
        assert t10[0] == "1. Tarix 08:30\n2. Ona tili 09:25" and t10[4] == "1. Kimyo 08:30"
        assert any("jadvali yangilandi" in t for t in h.sent_to(STUDENT))  # o'quvchiga xabar bordi

        # "to'liq almashtirish" fayldagi sinfning boshqa kunlarini tozalaydi
        ws_bytes = xlsx(lambda wb: (lambda ws: (ws.append(["№", "Dushanba", "Chorshanba"]), ws.append([1, "Biologiya", "Tarix"])))(wb.create_sheet("9-A")))
        await h.doc(ADMIN, "yangi.xlsx", ws_bytes)
        await h.click(ADMIN, "admin:xl_apply:replace")
        a_days = {r.weekday for r in await rows(Schedule, Schedule.class_id == classes["9-A"])}
        assert a_days == {0, 2}  # Seshanba tozalandi
        assert len(await rows(Schedule, Schedule.class_id == classes["10-A"])) == 2  # boshqa sinf tegilmadi

        # bekor qilish hech narsani o'zgartirmaydi
        await h.doc(ADMIN, "x.xlsx", xlsx(lambda wb: (lambda ws: (ws.append(["", "Dushanba", "Seshanba"]), ws.append([1, "Z", "Y"])))(wb.create_sheet("9-A"))))
        before = {(r.class_id, r.weekday, r.text) for r in await rows(Schedule)}
        await h.click(ADMIN, "admin:xl_cancel")
        assert {(r.class_id, r.weekday, r.text) for r in await rows(Schedule)} == before

        # eksport -> qayta import: bir xil natija (roundtrip)
        async with SessionLocal() as s:
            exported = await build_export(s)
        parsed = parse_workbook(exported)
        assert parsed.classes["9-A"] == {0: "1. Biologiya", 2: "1. Tarix"}
        assert parsed.classes["10-A"][0] == "1. Tarix 08:30\n2. Ona tili 09:25"

        # xato holatlar
        h.clear()
        await h.doc(ADMIN, "buzuq.xlsx", b"bu excel emas")
        assert h.has("xlsx formatida emas")
        h.clear()
        await h.doc(ADMIN, "eski.xls", b"x")
        assert h.has("Faqat")
        h.clear()
        await h.doc(ADMIN, "katta.xlsx", b"x", size=10 * 1024 * 1024)
        assert h.has("juda katta")
        h.clear()
        await h.doc(ADMIN, "rasm.pdf", b"x")  # xlsx emas -> e'tiborsiz
        assert not h.has("tahlil")

        # oddiy foydalanuvchi fayl yuborsa, hech narsa o'zgarmaydi
        before = {(r.class_id, r.weekday, r.text) for r in await rows(Schedule)}
        await h.doc(STUDENT, "jadval.xlsx", xlsx(lambda wb: (lambda ws: (ws.append(["", "Dushanba", "Seshanba"]), ws.append([1, "HACK", "HACK"])))(wb.create_sheet("9-A"))))
        await h.click(STUDENT, "admin:xl_apply:replace")
        assert {(r.class_id, r.weekday, r.text) for r in await rows(Schedule)} == before
        await engine.dispose()

    asyncio.run(run())
