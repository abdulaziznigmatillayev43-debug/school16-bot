"""Shaxsiy kabinet: login/parol xavfsizligi, ma'lumot yig'ish va sertifikat PDF."""
import asyncio
import hashlib
import hmac
import io
import os
import re
import secrets
from datetime import timedelta
from html import escape

from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models import (
    Achievement,
    Attendance,
    Certificate,
    Grade,
    Homework,
    Olympiad,
    OlympiadReg,
    ParentChild,
    Role,
    Subject,
    User,
)
from src.services.fonts import get_fonts, pdf_text
from src.services.school import (
    attendance_stats,
    avg_grade,
    badge,
    children_of,
    class_name,
    leaderboard,
    points,
)
from src.utils.common import aware, fmt_date, today, utcnow

LOGIN_RE = re.compile(r"^[a-z0-9_.]{4,20}$")
ITERATIONS = 200_000
SESSION = timedelta(hours=2)
MAX_FAILS = 5
LOCK = timedelta(minutes=15)


# ---------------- parol xavfsizligi ----------------
def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, digest_hex = stored.split("$", 1)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), ITERATIONS)
        return hmac.compare_digest(digest.hex(), digest_hex)
    except ValueError:
        return False


async def ahash(password: str) -> str:
    return await asyncio.to_thread(hash_password, password)


async def averify(password: str, stored: str | None) -> bool:
    return bool(stored) and await asyncio.to_thread(verify_password, password, stored)


def validate_login(login: str) -> str | None:
    if not LOGIN_RE.match(login):
        return "Login 4-20 belgi: kichik lotin harflari, raqamlar, nuqta yoki pastki chiziq (masalan: ali_2010)."
    return None


def validate_password(password: str, login: str | None = None) -> str | None:
    if len(password) < 6 or len(password) > 64:
        return "Parol kamida 6, ko'pi bilan 64 belgi bo'lsin."
    if login and password.lower() == login.lower():
        return "Parol login bilan bir xil bo'lmasin."
    if password.isdigit() and len(set(password)) == 1:
        return "Parol juda oddiy (bir xil raqamlar)."
    return None


async def login_taken(session: AsyncSession, login: str, exclude_id: int | None = None) -> bool:
    q = select(User.id).where(User.cabinet_login == login)
    if exclude_id:
        q = q.where(User.id != exclude_id)
    return await session.scalar(q) is not None


def session_active(user: User) -> bool:
    return bool(user.cabinet_login and user.cabinet_session_until and aware(user.cabinet_session_until) > utcnow())


def locked_minutes(user: User) -> int:
    """Qulf qolgan daqiqalar (0 = qulflanmagan)."""
    if user.cabinet_locked_until and aware(user.cabinet_locked_until) > utcnow():
        return int((aware(user.cabinet_locked_until) - utcnow()).total_seconds() // 60) + 1
    return 0


def register_fail(user: User) -> int:
    """Muvaffaqiyatsiz urinishni hisoblaydi; qolgan urinishlar sonini qaytaradi (0 bo'lsa qulflanadi)."""
    user.cabinet_fails = (user.cabinet_fails or 0) + 1
    left = MAX_FAILS - user.cabinet_fails
    if left <= 0:
        user.cabinet_locked_until = utcnow() + LOCK
        user.cabinet_fails = 0
        return 0
    return left


def start_session(user: User) -> None:
    user.cabinet_session_until = utcnow() + SESSION
    user.cabinet_fails = 0
    user.cabinet_locked_until = None


def reset_credentials(user: User) -> None:
    user.cabinet_login = user.cabinet_hash = user.cabinet_session_until = user.cabinet_locked_until = None
    user.cabinet_fails = 0


# ---------------- ruxsat ----------------
async def allowed_target(session: AsyncSession, user: User, sid: int | None) -> User | None:
    """Kabinet egasi ko'ra oladigan o'quvchi: o'quvchi — o'zi, ota-ona — faqat ulangan farzandlari."""
    if user.role == Role.STUDENT.value:
        return user if sid in (None, user.id) else None
    if user.role == Role.PARENT.value and sid:
        linked = await session.scalar(select(ParentChild.id).where(ParentChild.parent_id == user.id, ParentChild.student_id == sid))
        return await session.get(User, sid) if linked else None
    return None


# ---------------- ma'lumotlar ----------------
async def ranks(session: AsyncSession, st: User) -> tuple[int | None, int | None]:
    board = await leaderboard(session, 100000)
    school = next((i for i, (u, _) in enumerate(board, 1) if u.id == st.id), None)
    same = [x for x in board if x[0].class_id == st.class_id]
    cls = next((i for i, (u, _) in enumerate(same, 1) if u.id == st.id), None)
    return school, cls


async def active_homework(session: AsyncSession, st: User, limit: int = 10) -> list[tuple[Homework, str]]:
    if not st.class_id:
        return []
    q = (
        select(Homework, Subject.name).join(Subject, Subject.id == Homework.subject_id)
        .where(Homework.class_id == st.class_id,
               or_(Homework.due_date >= today(), Homework.created_at >= utcnow() - timedelta(days=14)))
        .order_by(Homework.id.desc()).limit(limit)
    )
    return [(h, n) for h, n in (await session.execute(q)).all()]


async def certificate_items(session: AsyncSession, st: User) -> list[dict]:
    items = []
    for c in (await session.scalars(select(Certificate).where(Certificate.user_id == st.id).order_by(Certificate.id.desc()))).all():
        items.append({"cb": f"cab:cert:{c.id}", "title": c.title, "date": c.created_at, "kind": c.kind})
    q = (
        select(OlympiadReg, Olympiad.title).join(Olympiad, Olympiad.id == OlympiadReg.olympiad_id)
        .where(OlympiadReg.user_id == st.id, OlympiadReg.cert_file_id.is_not(None))
    )
    for reg, title in (await session.execute(q)).all():
        items.append({"cb": f"cab:ocert:{reg.id}", "title": f"{title} (olimpiada)", "date": reg.created_at, "kind": "olympiad"})
    return items


async def dashboard_text(session: AsyncSession, st: User) -> str:
    avg = await avg_grade(session, st.id)
    n_grades = await session.scalar(select(func.count()).select_from(Grade).where(Grade.student_id == st.id)) or 0
    present, total = await attendance_stats(session, st.id)
    pts = await points(session, st.id)
    school_rank, class_rank = await ranks(session, st)
    hw = await active_homework(session, st)
    certs = await certificate_items(session, st)
    rank_txt = f"#{school_rank} maktabda" + (f" · #{class_rank} sinfda" if class_rank else "") if school_rank else "hali reytingda yo'q"
    return (
        f"🪪 <b>Shaxsiy kabinet</b>\n"
        f"👤 {escape(st.full_name)} · 🏫 {escape(await class_name(session, st.class_id))}\n"
        f"━━━━━━━━━━━━━━\n"
        f"📊 O'rtacha baho: <b>{f'{avg:.2f}' if avg else '—'}</b> ({n_grades} ta baho)\n"
        f"✅ Davomat: <b>{f'{present * 100 / total:.0f}%' if total else '—'}</b> ({present}/{total} kun)\n"
        f"🏆 Reyting: <b>{rank_txt}</b>\n"
        f"⭐ Ball: <b>{pts}</b> · {badge(pts)}\n"
        f"📝 Faol uy vazifalari: <b>{len(hw)}</b>\n"
        f"📜 Sertifikatlar: <b>{len(certs)}</b>"
    )


async def grades_text(session: AsyncSession, st: User) -> str:
    q = (
        select(Grade.value, Subject.name, Grade.created_at).join(Subject, Subject.id == Grade.subject_id)
        .where(Grade.student_id == st.id).order_by(Grade.id.desc()).limit(120)
    )
    by_subject: dict[str, list[tuple[int, object]]] = {}
    for value, name, created in (await session.execute(q)).all():
        by_subject.setdefault(name, []).append((value, created))
    if not by_subject:
        return "📊 <b>Baholarim</b>\n\n<i>Hozircha baho qo'yilmagan.</i>"
    lines = []
    for name, items in by_subject.items():
        values = [v for v, _ in items]
        recent = ", ".join(f"{v} <i>({c:%d.%m})</i>" for v, c in items[:4])
        lines.append(f"📘 <b>{escape(name)}</b> — o'rtacha <b>{sum(values) / len(values):.2f}</b>\n    {recent}")
    overall = await avg_grade(session, st.id)
    return "📊 <b>Baholarim</b>\n\n" + "\n\n".join(lines) + f"\n\n📈 Umumiy o'rtacha: <b>{overall:.2f}</b>"


async def attendance_text(session: AsyncSession, st: User) -> str:
    present, total = await attendance_stats(session, st.id)
    if not total:
        return "✅ <b>Davomat</b>\n\n<i>Hozircha davomat belgilanmagan.</i>"
    q = select(Attendance.day).where(Attendance.student_id == st.id, Attendance.present.is_(False)).order_by(Attendance.day.desc()).limit(10)
    absent = [fmt_date(d) for d in (await session.scalars(q)).all()]
    month_start = today().replace(day=1)
    m_total = await session.scalar(select(func.count()).select_from(Attendance).where(Attendance.student_id == st.id, Attendance.day >= month_start)) or 0
    m_present = await session.scalar(select(func.count()).select_from(Attendance).where(
        Attendance.student_id == st.id, Attendance.day >= month_start, Attendance.present.is_(True))) or 0
    text = (
        f"✅ <b>Davomat</b>\n\n📅 Jami: <b>{present}/{total}</b> kun ({present * 100 / total:.0f}%)\n"
        f"🗓 Shu oy: <b>{m_present}/{m_total}</b>\n"
    )
    text += ("\n❌ Kelmagan kunlar:\n" + "\n".join(f"• {d}" for d in absent)) if absent else "\n🎉 Qoldirilgan kun yo'q!"
    return text


async def homework_text(session: AsyncSession, st: User) -> str:
    items = await active_homework(session, st)
    if not items:
        return "📝 <b>Uy vazifalari</b>\n\n<i>Hozircha faol vazifa yo'q.</i>"
    lines = []
    for hw, name in items:
        if hw.due_date is None:
            status = ""
        elif hw.due_date < today():
            status = f"\n⚠️ Muddati o'tgan ({fmt_date(hw.due_date)})"
        elif hw.due_date == today():
            status = "\n🔥 Muddat: <b>bugun</b>"
        elif hw.due_date == today() + timedelta(days=1):
            status = "\n⏰ Muddat: <b>ertaga</b>"
        else:
            status = f"\n📅 Muddat: {fmt_date(hw.due_date)}"
        lines.append(f"📘 <b>{escape(name)}</b> · {hw.created_at:%d.%m}\n{escape(hw.text)}{status}")
    return "📝 <b>Uy vazifalari</b>\n\n" + "\n\n".join(lines)


async def rating_text(session: AsyncSession, st: User) -> str:
    pts = await points(session, st.id)
    school_rank, class_rank = await ranks(session, st)
    recent = (await session.scalars(select(Achievement).where(Achievement.user_id == st.id).order_by(Achievement.id.desc()).limit(5))).all()
    nxt = next(((th, nm) for th, nm in ((10, "🥉 Bronza"), (25, "🥈 Kumush"), (50, "🥇 Oltin")) if pts < th), None)
    text = (
        f"🏆 <b>Reyting</b>\n\n⭐ Ball: <b>{pts}</b> · {badge(pts)}\n"
        f"🏫 Maktabda: <b>{f'#{school_rank}' if school_rank else '—'}</b>\n"
        f"👥 Sinfda: <b>{f'#{class_rank}' if class_rank else '—'}</b>\n"
    )
    if nxt:
        text += f"\n🎯 {nxt[1]} nishoni uchun yana <b>{nxt[0] - pts}</b> ball kerak."
    if recent:
        text += "\n\n🎓 So'nggi yutuqlar:\n" + "\n".join(f"• {escape(a.title)} (+{a.points})" for a in recent)
    return text


# ---------------- sertifikat ----------------
def new_certificate_number() -> str:
    return f"S16-{today().year}-{secrets.token_hex(3).upper()}"


def _wrap(text: str, font: str, size: int, max_width: float) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if pdfmetrics.stringWidth(trial, font, size) <= max_width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    return lines + ([cur] if cur else [])


def build_certificate_pdf(name: str, title: str, number: str, date_str: str, issuer: str) -> bytes:
    regular, bold = get_fonts()
    w, h = landscape(A4)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(w, h))
    c.setStrokeColorRGB(0.1, 0.25, 0.55)
    c.setLineWidth(4)
    c.rect(24, 24, w - 48, h - 48)
    c.setLineWidth(1)
    c.rect(34, 34, w - 68, h - 68)
    c.setFillColorRGB(0.1, 0.25, 0.55)
    c.setFont(bold, 18)
    c.drawCentredString(w / 2, h - 90, pdf_text("16-MAKTAB", bold))
    c.setFont(bold, 44)
    c.drawCentredString(w / 2, h - 150, pdf_text("SERTIFIKAT", bold))
    c.setFillColorRGB(0.2, 0.2, 0.2)
    c.setFont(regular, 16)
    c.drawCentredString(w / 2, h - 200, pdf_text("Ushbu sertifikat quyidagi o'quvchiga taqdim etiladi:", regular))
    c.setFillColorRGB(0.1, 0.25, 0.55)
    size = 34
    while pdfmetrics.stringWidth(pdf_text(name, bold), bold, size) > w - 140 and size > 16:
        size -= 2
    c.setFont(bold, size)
    c.drawCentredString(w / 2, h - 255, pdf_text(name, bold))
    c.setFillColorRGB(0.2, 0.2, 0.2)
    c.setFont(regular, 20)
    y = h - 305
    for line in _wrap(pdf_text(title, regular), regular, 20, w - 160)[:4]:
        c.drawCentredString(w / 2, y, line)
        y -= 28
    c.setFont(regular, 12)
    c.drawString(60, 70, pdf_text(f"Sana: {date_str}", regular))
    c.drawString(60, 52, pdf_text(f"Raqam: {number}", regular))
    c.drawRightString(w - 60, 70, pdf_text(f"Bergan: {issuer}", regular))
    c.drawRightString(w - 60, 52, pdf_text("Tekshirish: botda /tekshir " + number, regular))
    c.save()
    return buf.getvalue()


async def children_summary(session: AsyncSession, parent: User) -> list[User]:
    return await children_of(session, parent.id)
