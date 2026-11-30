from datetime import timedelta

from sqlalchemy import Float, cast, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models import Attendance, Grade, Homework, SchoolClass, Ticket, TicketStatus, User
from src.services.school import leaderboard
from src.utils.common import utcnow


async def collect(s: AsyncSession) -> dict:
    now = utcnow()

    async def active_since(days: int) -> int:
        q = select(func.count()).select_from(User).where(User.last_seen_at >= now - timedelta(days=days))
        return await s.scalar(q) or 0

    roles = dict((await s.execute(select(User.role, func.count()).group_by(User.role))).all())
    avg = func.avg(cast(Grade.value, Float))
    top_classes = (await s.execute(
        select(SchoolClass.name, avg).join(User, User.class_id == SchoolClass.id)
        .join(Grade, Grade.student_id == User.id).group_by(SchoolClass.id).order_by(desc(avg)).limit(3)
    )).all()
    work: dict[int, int] = {}
    for model in (Grade, Homework):
        for tid, n in (await s.execute(select(model.teacher_id, func.count()).group_by(model.teacher_id))).all():
            work[tid] = work.get(tid, 0) + n
    top_teachers = []
    for tid, n in sorted(work.items(), key=lambda x: -x[1])[:3]:
        teacher = await s.get(User, tid)
        top_teachers.append((teacher.full_name if teacher else "?", n))
    present = await s.scalar(select(func.count()).select_from(Attendance).where(Attendance.present.is_(True))) or 0
    total = await s.scalar(select(func.count()).select_from(Attendance)) or 0
    return {
        "total": sum(roles.values()),
        "roles": roles,
        "dau": await active_since(1),
        "wau": await active_since(7),
        "mau": await active_since(30),
        "top_classes": [(n, float(a)) for n, a in top_classes],
        "top_teachers": top_teachers,
        "top_students": [(u.full_name, p) for u, p in await leaderboard(s, 3)],
        "attendance_pct": present * 100 / total if total else None,
        "open_tickets": await s.scalar(
            select(func.count()).select_from(Ticket).where(Ticket.status == TicketStatus.OPEN.value)
        ) or 0,
    }


def summary_lines(d: dict) -> list[str]:
    fmt = lambda items, unit="": [f"   {i + 1}. {n} - {v:.2f}{unit}" if isinstance(v, float) else f"   {i + 1}. {n} - {v}{unit}" for i, (n, v) in enumerate(items)] or ["   -"]  # noqa: E731
    return [
        f"Foydalanuvchilar: {d['total']}  (oquvchi {d['roles'].get('student', 0)}, oqituvchi {d['roles'].get('teacher', 0)}, "
        f"ota-ona {d['roles'].get('parent', 0)})",
        f"DAU: {d['dau']}   WAU: {d['wau']}   MAU: {d['mau']}",
        "Davomat: " + (f"{d['attendance_pct']:.0f}%" if d["attendance_pct"] is not None else "-"),
        f"Ochiq murojaatlar: {d['open_tickets']}",
        "Eng yaxshi sinflar (ortacha baho):", *fmt(d["top_classes"]),
        "Eng faol oqituvchilar (baho+vazifa):", *fmt(d["top_teachers"]),
        "Eng faol oquvchilar (ball):", *fmt(d["top_students"]),
    ]
