import io

from openpyxl import Workbook
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models import Attendance, Grade, SchoolClass, Subject, Ticket, User
from src.services.analytics import summary_lines
from src.services.fonts import get_fonts


async def build_xlsx(s: AsyncSession) -> bytes:
    classes = {c.id: c.name for c in (await s.scalars(select(SchoolClass))).all()}
    users = {u.id: u for u in (await s.scalars(select(User))).all()}
    subjects = {x.id: x.name for x in (await s.scalars(select(Subject))).all()}
    wb = Workbook()
    ws = wb.active
    ws.title = "Foydalanuvchilar"
    ws.append(["ID", "Telegram ID", "Ism", "Username", "Rol", "Sinf", "Tasdiqlangan", "Ro'yxatdan o'tgan"])
    for u in users.values():
        ws.append([u.id, u.telegram_id, u.full_name, u.username or "", u.role, classes.get(u.class_id, ""),
                   "ha" if u.is_verified else "yo'q", u.created_at.strftime("%Y-%m-%d %H:%M") if u.created_at else ""])
    ws = wb.create_sheet("Baholar")
    ws.append(["O'quvchi", "Sinf", "Fan", "Baho", "Sana"])
    for g in (await s.scalars(select(Grade).order_by(Grade.id))).all():
        st = users.get(g.student_id)
        ws.append([st.full_name if st else "?", classes.get(st.class_id, "") if st else "", subjects.get(g.subject_id, "?"),
                   g.value, g.created_at.strftime("%Y-%m-%d") if g.created_at else ""])
    ws = wb.create_sheet("Davomat")
    ws.append(["O'quvchi", "Sinf", "Sana", "Qatnashdi"])
    for a in (await s.scalars(select(Attendance).order_by(Attendance.day))).all():
        st = users.get(a.student_id)
        ws.append([st.full_name if st else "?", classes.get(a.class_id, ""), a.day.isoformat(), "ha" if a.present else "yo'q"])
    ws = wb.create_sheet("Murojaatlar")
    ws.append(["Tracking ID", "Tur", "Holat", "Matn", "Sana"])
    for t in (await s.scalars(select(Ticket).order_by(Ticket.id))).all():
        ws.append([t.tracking_id, t.kind, t.status, t.text, t.created_at.strftime("%Y-%m-%d") if t.created_at else ""])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_pdf(data: dict, date_str: str) -> bytes:
    font, _ = get_fonts()
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    _, h = A4
    y = h - 60
    c.setFont(font, 16)
    c.drawString(50, y, f"16-MAKTAB - Analytics hisoboti ({date_str})")
    y -= 36
    c.setFont(font, 11)
    for line in summary_lines(data):
        c.drawString(50, y, line)
        y -= 20
        if y < 60:
            c.showPage()
            c.setFont(font, 11)
            y = h - 60
    c.save()
    return buf.getvalue()
