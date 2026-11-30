"""To'liq ssenariy: har bir rol, har bir asosiy funksiya, so'ng barcha tugmalarni avtomatik bosib chiqish."""
import asyncio

import pyotp
from sqlalchemy import select

from src.database.base import Base
from src.database.session import SessionLocal, engine
from src.models import (
    Achievement,
    Announcement,
    Attendance,
    Event,
    Grade,
    Homework,
    LibraryItem,
    Olympiad,
    OlympiadReg,
    ParentChild,
    Poll,
    PollVote,
    Quiz,
    QuizResult,
    Schedule,
    SchoolClass,
    Subject,
    Ticket,
    User,
)
from tests.harness import Harness

ADMIN, STUDENT, TEACHER, PARENT = 5, 7, 8, 9


async def q(model, *conds):
    async with SessionLocal() as s:
        return (await s.scalars(select(model).where(*conds))).all()


async def one(model, *conds):
    rows = await q(model, *conds)
    assert rows, f"{model.__name__} topilmadi"
    return rows[0]


async def crawl(h: Harness, uid: int, first: str) -> set[str]:
    """Ekrandagi barcha callback tugmalarni ketma-ket bosadi. Birorta handler xato bersa test yiqiladi."""
    seen, queue = set(), [first]
    while queue:
        data = queue.pop(0)
        if data in seen:
            continue
        seen.add(data)
        h.clear()
        try:
            await h.click(uid, data)
        except Exception as exc:  # noqa: BLE001
            raise AssertionError(f"callback {data!r} (user {uid}) xato berdi: {exc!r}") from exc
        queue += [d for d in h.buttons() if d not in seen]
    return seen


def test_everything(monkeypatch):
    async def run():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        h = Harness()

        # ================= ADMIN: sinf, fan, jadval =================
        await h.msg(ADMIN, "/start")
        assert h.has("16-MAKTAB")
        await h.click(ADMIN, "role:admin")
        assert h.has("ADMIN PANEL")
        await h.click(ADMIN, "admin:cnew")
        await h.msg(ADMIN, "9-A, 9-B")
        await h.click(ADMIN, "admin:snew")
        await h.msg(ADMIN, "Matematika, Fizika")
        cid = (await one(SchoolClass, SchoolClass.name == "9-A")).id
        sid = (await one(Subject, Subject.name == "Matematika")).id
        await h.click(ADMIN, f"admin:schd:{cid}:0")
        await h.msg(ADMIN, "1. Matematika 08:30")
        assert (await one(Schedule)).text.startswith("1. Matematika")

        # ================= O'QUVCHI =================
        await h.msg(STUDENT, "/start")
        await h.click(STUDENT, "role:student")
        h.clear()
        await h.click(STUDENT, "sch:view")
        assert h.has("Sinfingizni tanlang") or h.has("sinfingizni tanlang")
        await h.click(STUDENT, f"profile:setclass:{cid}")
        h.clear()
        await h.click(STUDENT, f"sch:d:{cid}:0")
        assert h.has("08:30")
        student = await one(User, User.telegram_id == STUDENT)
        assert student.class_id == cid and student.link_code

        # ================= O'QITUVCHI (tasdiqsiz bloklanadi) =================
        await h.msg(TEACHER, "/start")
        await h.click(TEACHER, "role:teacher")
        h.clear()
        await h.click(TEACHER, "hw:new")
        assert h.alerts(), "tasdiqlanmagan o'qituvchiga ruxsat berilmasligi kerak"
        await h.click(ADMIN, f"admin:verify:{TEACHER}")
        assert (await one(User, User.telegram_id == TEACHER)).is_verified

        # uy vazifasi
        await h.click(TEACHER, "hw:new")
        await h.click(TEACHER, f"hw:cls:{cid}")
        await h.click(TEACHER, f"hw:sub:{cid}:{sid}")
        await h.msg(TEACHER, "Bet 5 mashq 3")
        await h.msg(TEACHER, "05.12.2026")
        assert (await one(Homework)).text == "Bet 5 mashq 3"
        h.clear()
        await h.click(STUDENT, "hw:view")
        assert h.has("mashq 3") and h.has("05.12.2026")

        # baho
        await h.click(TEACHER, f"gr:st:{student.id}")
        await h.click(TEACHER, f"gr:sub:{student.id}:{sid}")
        await h.click(TEACHER, f"gr:val:{student.id}:{sid}:5")
        assert (await one(Grade)).value == 5
        h.clear()
        await h.click(STUDENT, "gr:my")
        assert h.has("5.00")

        # davomat
        await h.click(TEACHER, f"att:cls:{cid}")
        await h.click(TEACHER, f"att:t:{student.id}")
        await h.click(TEACHER, "att:save")
        assert (await one(Attendance)).present is False

        # ball
        await h.click(TEACHER, f"rate:st:{student.id}")
        await h.click(TEACHER, f"rate:pts:{student.id}:5")
        await h.msg(TEACHER, "Darsda faol")
        assert (await one(Achievement)).points == 5
        h.clear()
        await h.click(STUDENT, "rate:top")
        assert h.has("User7") and h.has("5</b> ball")

        # test (quiz)
        await h.click(TEACHER, f"qz:cls:{cid}")
        await h.msg(TEACHER, "Algebra testi")
        await h.msg(TEACHER, "Savol xato formatda")  # xato format rad etilishi kerak
        assert h.has("savolda") and h.has("variant")
        await h.msg(TEACHER, "2 + 2 nechiga teng?\nA) 3\n*B) 4\nC) 5\n\nPoytaxt?\n*A) Toshkent\nB) Samarqand")
        quiz = await one(Quiz)
        await h.click(STUDENT, f"qz:start:{quiz.id}")
        await h.click(STUDENT, f"qz:a:{quiz.id}:0:1")
        await h.click(STUDENT, f"qz:a:{quiz.id}:1:1")  # ikkinchisi xato
        res = await one(QuizResult)
        assert (res.score, res.total) == (1, 2)

        # ================= OTA-ONA =================
        await h.msg(PARENT, "/start")
        await h.click(PARENT, "role:parent")
        await h.click(PARENT, "profile:link")
        await h.msg(PARENT, student.link_code)
        assert (await one(ParentChild)).student_id == student.id
        h.clear()
        await h.click(PARENT, "gr:my")
        assert h.has("User7") and h.has("5.00")
        h.clear()
        await h.click(PARENT, "att:view")
        assert h.has("Kelmagan")
        notes = await q(Announcement)  # hali yo'q
        assert not notes
        # ota-ona -> o'qituvchi xabari
        await h.click(PARENT, f"msg:to:{TEACHER}")
        h.clear()
        await h.msg(PARENT, "Farzandim haqida savol bor")
        assert any("savol bor" in t for t in h.sent_to(TEACHER))

        # ================= YANGILIKLAR (media bilan) =================
        await h.click(ADMIN, "admin:news_to:all")
        await h.msg(ADMIN, "Yangi o'quv yili")
        await h.msg(ADMIN, "Darslar 1-sentabrda boshlanadi")
        await h.click(ADMIN, "news:skip")
        news = await one(Announcement)
        h.clear()
        await h.click(STUDENT, f"news:v:{news.id}")
        await h.click(STUDENT, f"news:r:{news.id}:like")
        await h.click(STUDENT, f"news:r:{news.id}:save")
        h.clear()
        await h.click(STUDENT, "news:saved")
        assert h.has("Saqlangan") and f"news:v:{news.id}" in h.buttons()
        # o'qituvchi sinfga e'lon (rasm bilan)
        await h.click(TEACHER, f"news:tcls:{cid}")
        await h.msg(TEACHER, "Ertaga qisqartirilgan dars")
        await h.msg(TEACHER, "Soat 12:00 da tugaydi")
        await h.msg(TEACHER, photo=[{"file_id": "PH1", "file_unique_id": "p", "width": 1, "height": 1}])
        assert len(await q(Announcement)) == 2

        # ================= KUTUBXONA =================
        await h.click(TEACHER, "lib:ucat:0")
        await h.doc(TEACHER, "algebra.pdf")
        await h.msg(TEACHER, "Algebra 9-sinf")
        await h.msg(TEACHER, "Matematika")
        item = await one(LibraryItem)
        h.clear()
        await h.click(STUDENT, "lib:cat:0")
        assert f"lib:get:{item.id}" in h.buttons()
        await h.click(STUDENT, "lib:search")
        h.clear()
        await h.msg(STUDENT, "algebra")
        assert f"lib:get:{item.id}" in h.buttons()
        await h.click(STUDENT, f"lib:get:{item.id}")

        # ================= SO'ROVNOMA =================
        await h.click(ADMIN, "admin:poll_new")
        await h.msg(ADMIN, "Maktab oshxonasi yoqdimi?")
        await h.msg(ADMIN, "Ha\nYo'q")
        poll = await one(Poll)
        await h.click(STUDENT, f"poll:vote:{poll.id}:0")
        await h.click(STUDENT, f"poll:vote:{poll.id}:1")  # ikkinchi marta ovoz bermaydi
        assert len(await q(PollVote)) == 1
        await h.click(ADMIN, f"admin:poll_export:{poll.id}")
        assert any(type(c).__name__ == "SendDocument" for c in h.session.calls)

        # ================= OLIMPIADA va TADBIR =================
        await h.click(ADMIN, "admin:ol_new")
        await h.msg(ADMIN, "Matematika olimpiadasi")
        await h.msg(ADMIN, "9-sinflar uchun")
        await h.msg(ADMIN, "15.12.2026")
        ol = await one(Olympiad)
        await h.click(STUDENT, f"ol:reg:{ol.id}")
        await h.click(STUDENT, f"ol:cert:{ol.id}")
        await h.msg(STUDENT, photo=[{"file_id": "CERT", "file_unique_id": "c", "width": 1, "height": 1}])
        assert (await one(OlympiadReg)).cert_file_id == "CERT"
        await h.click(ADMIN, f"admin:ol_res:{ol.id}")
        await h.msg(ADMIN, "1-o'rin: User7")
        assert (await one(Olympiad)).result_text.startswith("1-o'rin")
        await h.click(ADMIN, "admin:ev_new:meeting")
        await h.msg(ADMIN, "Ota-onalar yig'ilishi")
        await h.msg(ADMIN, "Maktab zalida soat 17:00")
        await h.msg(ADMIN, "20.12.2030")
        assert (await one(Event)).kind == "meeting"
        h.clear()
        await h.click(PARENT, "ev:list:meeting")
        assert h.has("Ota-onalar")

        # ================= MUROJAAT =================
        await h.click(STUDENT, "ticket:new:suggestion")
        await h.msg(STUDENT, "Taklifim bor")
        ticket = await one(Ticket)
        h.clear()
        await h.click(ADMIN, f"admin:reply:{ticket.id}")
        await h.msg(ADMIN, "Rahmat, ko'rib chiqamiz")
        assert any("chiqamiz" in t for t in h.sent_to(STUDENT))

        # ================= TARJIMON va AI =================
        async def fake_translate(text, target, source="auto"):
            return f"TR-{target}: {text}", "uz"

        monkeypatch.setattr("src.handlers.ai.translate", fake_translate)
        await h.click(STUDENT, "tr:d:uz:en")
        h.clear()
        await h.msg(STUDENT, "Salom dunyo")
        assert h.has("TR-en: Salom dunyo")
        await h.click(STUDENT, "tr:d:auto:ru")
        h.clear()
        await h.msg(STUDENT, "Hello")
        assert h.has("Aniqlangan til")

        await h.click(STUDENT, "ai:mode:math")
        h.clear()
        await h.msg(STUDENT, "2x+3=7")
        assert h.has("AI hali ulanmagan")  # kalit yo'q: do'stona xabar

        async def fake_ask(system, prompt):
            return "x = 2 <b>"

        monkeypatch.setattr("src.handlers.ai.ask", fake_ask)
        h.clear()
        await h.msg(STUDENT, "2x+3=7")
        assert h.has("x = 2 &lt;b&gt;")  # HTML escape qilingan

        # ================= ADMIN: foydalanuvchilar, analytics, eksport =================
        h.clear()
        await h.click(ADMIN, f"admin:u:{student.id}")
        assert h.has("User7")
        await h.click(ADMIN, "admin:analytics")
        assert h.has("DAU")
        await h.click(ADMIN, "admin:export:xlsx")
        await h.click(ADMIN, "admin:export:pdf")
        assert sum(type(c).__name__ == "SendDocument" for c in h.session.calls) == 2

        # ================= 2FA =================
        await h.msg(ADMIN, "/2fa")
        secret = (await one(User, User.telegram_id == ADMIN)).totp_secret
        await h.msg(ADMIN, pyotp.TOTP(secret).now())
        assert (await one(User, User.telegram_id == ADMIN)).totp_enabled
        async with SessionLocal() as s:  # sessiyani tugatamiz
            u = await s.scalar(select(User).where(User.telegram_id == ADMIN))
            u.admin_session_until = None
            await s.commit()
        h.clear()
        await h.click(ADMIN, "admin:stats")
        assert any("Sessiya tugagan" in a for a in h.alerts())
        h.clear()
        await h.msg(ADMIN, "/admin")
        assert h.has("2FA")
        await h.msg(ADMIN, "000000")
        assert h.has("Noto'g'ri kod")
        await h.msg(ADMIN, pyotp.TOTP(secret).now())
        assert h.has("ADMIN PANEL")
        await h.click(STUDENT, "admin:stats")  # oddiy foydalanuvchi admin tugmasini bosa olmaydi
        assert not h.has("Statistika")

        # ================= HAMMA TUGMALARNI BOSIB CHIQISH =================
        total = 0
        for uid, role in ((STUDENT, "student"), (TEACHER, "teacher"), (PARENT, "parent"), (ADMIN, "admin")):
            h.clear()
            await h.click(uid, f"role:{role}")
            first = [d for d in h.buttons() if d != "nav:home"]
            seen: set[str] = set()
            for start in first:
                if start not in seen:
                    seen |= await crawl(h, uid, start)
            total += len(seen)
        assert total > 150, f"kam tugma tekshirildi: {total}"
        await engine.dispose()

    asyncio.run(run())
