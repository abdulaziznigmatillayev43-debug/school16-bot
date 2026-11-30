"""Admin vositalari: haftalik jadval, nusxalash, kunlik o'zgarish, yangilikni tahrirlash va rejalash, tezkor buyruqlar."""
import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import select

from src.database.base import Base
from src.database.session import SessionLocal, engine
from src.models import Announcement, Schedule, ScheduleChange, SchoolClass
from src.scheduler.jobs import publish_due
from src.utils.common import today, utcnow
from src.utils.schedparse import parse_week, weekday_of
from tests.harness import Harness

ADMIN, STUDENT = 5, 7


def test_parse_week():
    r = parse_week("Dushanba\n1. Mat 08:30\n2. Ona tili\n\nSeshanba:\n1. Fizika")
    assert r == {0: "1. Mat 08:30\n2. Ona tili", 1: "1. Fizika"}
    assert parse_week("dush\nA\nju\nB") == {0: "A", 4: "B"}


@pytest.mark.parametrize("bad", ["", "1. Dars\nDushanba\nA", "Dushanba"])
def test_parse_week_errors(bad):
    with pytest.raises(ValueError):
        parse_week(bad)


def test_weekday_of():
    assert weekday_of("Dushanba:") == 0 and weekday_of("juma") == 4 and weekday_of("xxx") is None


async def rows(model, *conds):
    async with SessionLocal() as s:
        return (await s.scalars(select(model).where(*conds))).all()


def test_admin_tools():
    async def run():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        h = Harness()
        await h.msg(ADMIN, "/start")
        await h.click(ADMIN, "role:admin")
        await h.click(ADMIN, "admin:cnew")
        await h.msg(ADMIN, "10-A, 10-B")
        a = (await rows(SchoolClass, SchoolClass.name == "10-A"))[0].id
        b = (await rows(SchoolClass, SchoolClass.name == "10-B"))[0].id
        await h.msg(STUDENT, "/start")
        await h.click(STUDENT, "role:student")
        await h.click(STUDENT, f"profile:setclass:{a}")

        # --- butun hafta bir xabarda ---
        await h.click(ADMIN, f"admin:schw:{a}")
        h.clear()
        await h.msg(ADMIN, "1. dars\nDushanba\n1. Matematika 08:30")  # noto'g'ri: birinchi qator kun emas
        assert h.has("kun nomi")
        h.clear()
        await h.msg(ADMIN, "Dushanba\n1. Matematika 08:30\n2. Ona tili 09:25\n\nSeshanba\n1. Fizika 08:30")
        assert {r.weekday for r in await rows(Schedule, Schedule.class_id == a)} == {0, 1}
        assert any("jadvali yangilandi" in t for t in h.sent_to(STUDENT))
        h.clear()
        await h.click(STUDENT, f"sch:d:{a}:1")
        assert h.has("Fizika 08:30")
        await h.click(STUDENT, f"sch:week:{a}")
        assert h.has("Matematika 08:30") and h.has("Fizika")

        # --- kunni nusxalash va sinfdan sinfga ---
        await h.click(ADMIN, f"admin:schcp2:{a}:0:9")
        assert {r.weekday for r in await rows(Schedule, Schedule.class_id == a)} == {0, 1, 2, 3, 4, 5}
        await h.click(ADMIN, f"admin:schcc2:{b}:{a}")
        assert len(await rows(Schedule, Schedule.class_id == b)) == 6
        h.clear()
        await h.click(ADMIN, f"admin:schcp2:{b}:0:1")  # mavjud kun -> ishlaydi
        await h.click(ADMIN, f"admin:schd:{a}:2")
        await h.msg(ADMIN, "-")  # bitta kunni tozalash
        assert 2 not in {r.weekday for r in await rows(Schedule, Schedule.class_id == a)}

        # --- kunlik o'zgarish (faqat bitta sana) ---
        await h.click(ADMIN, f"admin:schx2:{a}:0")
        h.clear()
        await h.msg(ADMIN, "1-dars bekor qilindi")
        assert len(await rows(ScheduleChange)) == 1
        assert any("dars jadvalida" in t for t in h.sent_to(STUDENT))
        h.clear()
        wd = today().weekday()
        await h.click(STUDENT, f"sch:d:{a}:{min(wd, 5)}")
        if wd <= 5:
            assert h.has("bekor qilindi")

        # --- yangilik: yaratish, rejalash, tahrirlash ---
        await h.click(ADMIN, "admin:news_to:all")
        await h.msg(ADMIN, "Eski sarlavha")
        await h.msg(ADMIN, "Asl matn")
        await h.click(ADMIN, "news:skip")
        news = (await rows(Announcement))[0]
        assert f"admin:news_when:{news.id}" in h.buttons()
        await h.click(ADMIN, f"admin:news_when:{news.id}")
        h.clear()
        await h.msg(ADMIN, "01.01.2020 09:00")  # o'tgan vaqt rad etiladi
        assert h.has("o'tib ketgan")
        await h.msg(ADMIN, "bu format emas")
        assert h.has("Format")
        await h.msg(ADMIN, "01.01.2099 09:00")
        news = (await rows(Announcement))[0]
        assert news.publish_at is not None and news.pushed_at is None
        h.clear()
        await h.click(STUDENT, "news:list")
        assert f"news:v:{news.id}" not in h.buttons(), "rejalashtirilgan e'lon o'quvchiga ko'rinmasligi kerak"
        h.clear()
        await h.click(ADMIN, "news:list")
        assert f"news:v:{news.id}" in h.buttons()
        await h.click(ADMIN, "admin:news_pending")
        assert f"news:v:{news.id}" in h.buttons()

        # vaqti kelganda scheduler yuboradi
        async with SessionLocal() as s:
            row = await s.get(Announcement, news.id)
            row.publish_at = utcnow() - timedelta(minutes=1)
            await s.commit()
        h.clear()
        assert await publish_due(h.bot) == 1
        await asyncio.sleep(0.4)
        assert any("Eski sarlavha" in t for t in h.sent_to(STUDENT))
        assert (await rows(Announcement))[0].pushed_at is not None
        assert await publish_due(h.bot) == 0  # ikkinchi marta yuborilmaydi

        # tahrirlash
        await h.click(ADMIN, f"admin:news_ef:{news.id}:title")
        await h.msg(ADMIN, "Yangi sarlavha")
        await h.click(ADMIN, f"admin:news_ef:{news.id}:body")
        await h.msg(ADMIN, "Yangi matn")
        await h.click(ADMIN, f"admin:news_ef:{news.id}:media")
        await h.msg(ADMIN, photo=[{"file_id": "PH", "file_unique_id": "p", "width": 1, "height": 1}])
        edited = (await rows(Announcement))[0]
        assert (edited.title, edited.body, edited.media_file_id) == ("Yangi sarlavha", "Yangi matn", "PH")
        await h.click(ADMIN, f"admin:news_ef:{news.id}:media")
        await h.msg(ADMIN, "-")
        assert (await rows(Announcement))[0].media_file_id is None

        # --- tezkor buyruqlar ---
        h.clear()
        await h.msg(ADMIN, "/help_admin")
        assert h.has("/yangilik") and h.has("/rejalash")
        await h.msg(ADMIN, "/yangilik 10-A | Test haqida | Ertaga test bo'ladi")
        await asyncio.sleep(0.4)
        quick = [x for x in await rows(Announcement) if x.title == "Test haqida"][0]
        assert quick.class_id == a
        assert any("Test haqida" in t for t in h.sent_to(STUDENT))
        h.clear()
        await h.msg(ADMIN, "/xabar Hammaga salom")
        await asyncio.sleep(0.4)
        assert any("Hammaga salom" in t for t in h.sent_to(STUDENT))
        await h.msg(ADMIN, "/rejalash 01.01.2099 10:00 | Yangi yil | Qutlug' bo'lsin")
        assert [x for x in await rows(Announcement) if x.title == "Yangi yil"][0].publish_at is not None
        h.clear()
        await h.msg(ADMIN, "/jadval 10-A chor 1. Kimyo 08:30; 2. Biologiya 09:25")
        assert any(r.weekday == 2 and "Biologiya" in r.text for r in await rows(Schedule, Schedule.class_id == a))
        h.clear()
        await h.msg(ADMIN, "/jadval 10-A")
        assert h.has("Biologiya")
        await h.msg(ADMIN, "/jadval 99-Z")
        assert h.has("topilmadi")
        await h.msg(ADMIN, "/stat")
        assert h.has("Foydalanuvchilar")

        # oddiy foydalanuvchi buyruqlarni ishlata olmaydi
        before = len(await rows(Announcement))
        await h.msg(STUDENT, "/yangilik Hack | Hack")
        await h.msg(STUDENT, "/xabar Hack")
        assert len(await rows(Announcement)) == before
        await engine.dispose()

    asyncio.run(run())
