"""Shaxsiy kabinet: login/parol, qulflash, ruxsatlar, ota-ona, sertifikatlar."""
import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import select

from src.database.base import Base
from src.database.session import SessionLocal, engine
from src.models import Certificate, SchoolClass, Subject, User
from src.services.cabinet import (
    build_certificate_pdf,
    hash_password,
    validate_login,
    validate_password,
    verify_password,
)
from src.utils.common import utcnow
from tests.harness import Harness

ADMIN, STUDENT, TEACHER, PARENT, OTHER, STRANGER = 5, 7, 8, 9, 10, 11


def test_password_hashing():
    h = hash_password("Parol#2026")
    assert "Parol#2026" not in h and "$" in h
    assert verify_password("Parol#2026", h) and not verify_password("parol#2026", h)
    assert hash_password("Parol#2026") != h  # har safar boshqa salt
    assert not verify_password("x", "buzuq")


@pytest.mark.parametrize("login", ["ab", "Ali Valiyev", "ali-2010", "a" * 21, "жасур"])
def test_bad_logins(login):
    assert validate_login(login)


@pytest.mark.parametrize("login", ["ali_2010", "ali.valiyev", "abcd"])
def test_good_logins(login):
    assert validate_login(login) is None


def test_password_rules():
    assert validate_password("123") and validate_password("ali_2010", "ali_2010") and validate_password("111111")
    assert validate_password("Parol#2026", "ali") is None


def test_certificate_pdf_builds_with_long_text():
    pdf = build_certificate_pdf("Valiyev Ali Karimovich " * 3, "Matematika olimpiadasi 1-o'rin " * 6, "S16-2026-ABC123", "01.01.2026", "Admin")
    assert pdf.startswith(b"%PDF") and len(pdf) > 1500


async def one(model, *conds):
    async with SessionLocal() as s:
        rows = (await s.scalars(select(model).where(*conds))).all()
    assert rows, model.__name__
    return rows[0]


async def update_user(tid: int, **fields):
    async with SessionLocal() as s:
        u = await s.scalar(select(User).where(User.telegram_id == tid))
        for k, v in fields.items():
            setattr(u, k, v)
        await s.commit()


def pdfs(h):
    return [c for c in h.session.calls if type(c).__name__ == "SendDocument" and getattr(c.document, "data", b"").startswith(b"%PDF")]


def test_cabinet_flow():
    async def run():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        h = Harness()

        # --- tayyorgarlik: sinf, fan, o'quvchilar, o'qituvchi, ma'lumotlar ---
        await h.msg(ADMIN, "/start")
        await h.click(ADMIN, "role:admin")
        await h.click(ADMIN, "admin:cnew")
        await h.msg(ADMIN, "9-A")
        await h.click(ADMIN, "admin:snew")
        await h.msg(ADMIN, "Matematika")
        cid = (await one(SchoolClass)).id
        sub = (await one(Subject)).id
        for uid in (STUDENT, OTHER):
            await h.msg(uid, "/start")
            await h.click(uid, "role:student")
            await h.click(uid, f"profile:setclass:{cid}")
        stu = (await one(User, User.telegram_id == STUDENT)).id
        oth = (await one(User, User.telegram_id == OTHER)).id
        await h.msg(TEACHER, "/start")
        await h.click(TEACHER, "role:teacher")
        h.clear()
        await h.click(TEACHER, "cert:new")
        assert h.alerts(), "tasdiqlanmagan o'qituvchi sertifikat bera olmasligi kerak"
        await h.click(ADMIN, f"admin:verify:{TEACHER}")
        await h.click(TEACHER, f"gr:val:{stu}:{sub}:5")
        await h.click(TEACHER, f"hw:sub:{cid}:{sub}")
        await h.msg(TEACHER, "Bet 5 mashq 3")
        await h.msg(TEACHER, "-")
        await h.click(TEACHER, f"att:cls:{cid}")
        await h.click(TEACHER, f"att:t:{stu}")
        await h.click(TEACHER, "att:save")
        await h.click(TEACHER, f"rate:pts:{stu}:5")
        await h.msg(TEACHER, "Darsda faol")

        # --- kirishsiz hech narsa ko'rinmaydi ---
        h.clear()
        await h.click(STUDENT, "cab:open")
        assert h.has("Kabinet yaratish") or "cab:setup" in h.buttons()
        h.clear()
        await h.click(STUDENT, f"cab:gr:{stu}")
        assert not h.has("Baholarim") and "cab:setup" in h.buttons()

        # --- ro'yxatdan o'tish: login/parol qoidalari ---
        await h.click(STUDENT, "cab:setup")
        h.clear()
        await h.msg(STUDENT, "ab")
        assert h.has("Login 4-20")
        await h.msg(STUDENT, "ali_2010")
        h.clear()
        await h.msg(STUDENT, "123")
        assert h.has("kamida 6")
        h.clear()
        await h.msg(STUDENT, "Parol#2026")
        assert h.has("Kabinet yaratildi")
        assert any(type(c).__name__ == "DeleteMessage" for c in h.session.calls), "parol xabari o'chirilishi kerak"
        u = await one(User, User.id == stu)
        assert u.cabinet_login == "ali_2010" and "Parol#2026" not in u.cabinet_hash

        # login band bo'lsa rad etiladi
        await h.click(OTHER, "cab:setup")
        h.clear()
        await h.msg(OTHER, "ali_2010")
        assert h.has("band")

        # --- bo'limlar ---
        h.clear()
        await h.click(STUDENT, "cab:open")
        assert h.has("Shaxsiy kabinet") and h.has("5.00") and h.has("User7")
        for kind, needle in (("gr", "Matematika"), ("att", "Kelmagan"), ("hw", "mashq 3"), ("rt", "Ball"), ("cs", "Sertifikatlar")):
            h.clear()
            await h.click(STUDENT, f"cab:{kind}:{stu}")
            assert h.has(needle), kind
        # boshqa o'quvchining kabinetiga kira olmaydi
        h.clear()
        await h.click(STUDENT, f"cab:gr:{oth}")
        assert h.alerts() and not h.has("Baholarim")

        # --- chiqish va qayta kirish ---
        await h.click(STUDENT, "cab:logout")
        h.clear()
        await h.click(STUDENT, f"cab:gr:{stu}")
        assert not h.has("Baholarim")
        await h.click(STUDENT, "cab:open")
        await h.msg(STUDENT, "ali_2010")
        h.clear()
        await h.msg(STUDENT, "notogri")
        assert h.has("Qolgan urinishlar: <b>4</b>")
        await h.msg(STUDENT, "ali_2010")
        h.clear()
        await h.msg(STUDENT, "Parol#2026")
        assert h.has("Xush kelibsiz") and h.has("5.00")

        # --- qulflash: 5 ta xato ---
        await h.click(STUDENT, "cab:logout")
        await h.click(STUDENT, "cab:open")
        for _ in range(5):
            await h.msg(STUDENT, "ali_2010")
            h.clear()
            await h.msg(STUDENT, "xato_parol")
        assert h.has("qulflandi")
        h.clear()
        await h.click(STUDENT, "cab:open")
        assert h.has("qulflandi")  # to'g'ri parol ham o'tmaydi
        await update_user(STUDENT, cabinet_locked_until=utcnow() - timedelta(minutes=1))
        await h.click(STUDENT, "cab:open")
        await h.msg(STUDENT, "ali_2010")
        h.clear()
        await h.msg(STUDENT, "Parol#2026")
        assert h.has("Xush kelibsiz")

        # --- sessiya muddati tugasa qayta kirish talab qilinadi ---
        await update_user(STUDENT, cabinet_session_until=utcnow() - timedelta(minutes=1))
        h.clear()
        await h.click(STUDENT, f"cab:gr:{stu}")
        assert not h.has("Baholarim")

        # --- parolni almashtirish ---
        await h.click(STUDENT, "cab:open")
        await h.msg(STUDENT, "ali_2010")
        await h.msg(STUDENT, "Parol#2026")
        await h.click(STUDENT, "cab:chpass")
        await h.msg(STUDENT, "Yangi#Parol1")
        await h.click(STUDENT, "cab:logout")
        await h.click(STUDENT, "cab:open")
        await h.msg(STUDENT, "ali_2010")
        h.clear()
        await h.msg(STUDENT, "Parol#2026")  # eski parol endi o'tmaydi
        assert h.has("noto'g'ri")
        await h.msg(STUDENT, "ali_2010")
        h.clear()
        await h.msg(STUDENT, "Yangi#Parol1")
        assert h.has("Xush kelibsiz")

        # --- sertifikat berish (o'qituvchi) ---
        await h.click(TEACHER, f"cert:st:{stu}")
        h.clear()
        await h.msg(TEACHER, "Matematika olimpiadasi, 1-o'rin")
        cert = await one(Certificate, Certificate.kind == "award")
        assert cert.number.startswith("S16-") and cert.issued_by is not None
        assert len(pdfs(h)) == 2, "PDF ham o'quvchiga, ham o'qituvchiga yuborilishi kerak"
        h.clear()
        await h.click(STUDENT, f"cab:cs:{stu}")
        assert h.has("Matematika olimpiadasi") and f"cab:cert:{cert.id}" in h.buttons()
        h.clear()
        await h.click(STUDENT, f"cab:cert:{cert.id}")
        assert len(pdfs(h)) == 1

        # --- tekshirish buyrug'i (hamma uchun) ---
        h.clear()
        await h.msg(STRANGER, f"/tekshir {cert.number}")
        assert h.has("haqiqiy") and h.has("User7")
        h.clear()
        await h.msg(STRANGER, "/tekshir S16-2026-YOQQQQ")
        assert h.has("topilmadi")

        # --- o'quvchi o'zi yuklagan sertifikat (tasdiqlanmagan) ---
        await h.click(STUDENT, "cab:cadd")
        await h.doc(STUDENT, "ielts.pdf", b"x")
        await h.msg(STUDENT, "IELTS 6.5")
        own = await one(Certificate, Certificate.kind == "self")
        h.clear()
        await h.msg(STRANGER, f"/tekshir {own.number}")
        assert h.has("tasdiqlanmagan")

        # --- boshqa o'quvchi sertifikatini ocha olmaydi ---
        await h.msg(OTHER, "/start")
        await h.click(OTHER, "role:student")
        await h.click(OTHER, "cab:setup")
        await h.msg(OTHER, "vali_2011")
        await h.msg(OTHER, "Vali#Parol2")
        h.clear()
        await h.click(OTHER, f"cab:cert:{cert.id}")
        assert h.alerts() and not pdfs(h)

        # --- ota-ona: faqat ulangan farzandining kabineti ---
        await h.msg(PARENT, "/start")
        await h.click(PARENT, "role:parent")
        await h.click(PARENT, "profile:link")
        await h.msg(PARENT, (await one(User, User.id == stu)).link_code)
        await h.click(PARENT, "cab:setup")
        await h.msg(PARENT, "ota_ali")
        await h.msg(PARENT, "Ota#Parol3")
        h.clear()
        await h.click(PARENT, "cab:open")
        assert h.has("User7") and h.has("5.00")
        h.clear()
        await h.click(PARENT, f"cab:gr:{oth}")  # ulanmagan bola
        assert h.alerts() and not h.has("Baholarim")
        h.clear()
        await h.click(PARENT, f"cab:cert:{cert.id}")  # o'z farzandining sertifikati ochiladi
        assert len(pdfs(h)) == 1
        await h.click(PARENT, "cab:logout")
        # o'qituvchi kabinetga kira olmaydi
        h.clear()
        await h.click(TEACHER, "cab:open")
        assert h.alerts()

        # --- admin parolni tiklaydi ---
        h.clear()
        await h.click(ADMIN, f"admin:ucr:{stu}")
        assert (await one(User, User.id == stu)).cabinet_login is None
        assert any("tiklandi" in t for t in h.sent_to(STUDENT))
        h.clear()
        await h.click(STUDENT, "cab:open")
        assert "cab:setup" in h.buttons()
        await engine.dispose()

    asyncio.run(run())
