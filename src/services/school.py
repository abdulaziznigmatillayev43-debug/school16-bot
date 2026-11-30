from sqlalchemy import Float, cast, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from src.models import (
    Achievement,
    Attendance,
    Grade,
    ParentChild,
    Role,
    SchoolClass,
    Subject,
    User,
)


async def get_classes(s: AsyncSession) -> list[SchoolClass]:
    return list((await s.scalars(select(SchoolClass).order_by(SchoolClass.name))).all())


async def get_subjects(s: AsyncSession) -> list[Subject]:
    return list((await s.scalars(select(Subject).order_by(Subject.name))).all())


async def class_name(s: AsyncSession, class_id: int | None) -> str:
    if class_id is None:
        return "tanlanmagan"
    c = await s.get(SchoolClass, class_id)
    return c.name if c else "?"


async def students_of(s: AsyncSession, class_id: int) -> list[User]:
    q = select(User).where(User.role == Role.STUDENT.value, User.class_id == class_id, User.is_active.is_(True))
    return list((await s.scalars(q.order_by(User.full_name))).all())


async def children_of(s: AsyncSession, parent_id: int) -> list[User]:
    q = select(User).join(ParentChild, ParentChild.student_id == User.id).where(ParentChild.parent_id == parent_id)
    return list((await s.scalars(q.order_by(User.full_name))).all())


async def parents_of(s: AsyncSession, student_id: int) -> list[User]:
    q = select(User).join(ParentChild, ParentChild.parent_id == User.id).where(ParentChild.student_id == student_id)
    return list((await s.scalars(q)).all())


async def audience(s: AsyncSession, class_id: int | None = None) -> list[User]:
    """E'lon oluvchilar: sinf bo'yicha (o'quvchilar + ota-onalar) yoki hamma."""
    if class_id is None:
        q = select(User).where(User.role != Role.NONE.value, User.is_active.is_(True))
        return list((await s.scalars(q)).all())
    kids = aliased(User)
    parents_q = (
        select(User)
        .join(ParentChild, ParentChild.parent_id == User.id)
        .join(kids, kids.id == ParentChild.student_id)
        .where(kids.class_id == class_id)
    )
    users = await students_of(s, class_id) + list((await s.scalars(parents_q)).all())
    return list({u.id: u for u in users}.values())


async def user_class_ids(s: AsyncSession, user: User) -> list[int]:
    if user.role == Role.STUDENT.value:
        return [user.class_id] if user.class_id else []
    if user.role == Role.PARENT.value:
        return [k.class_id for k in await children_of(s, user.id) if k.class_id]
    return []


async def avg_grade(s: AsyncSession, student_id: int) -> float | None:
    v = await s.scalar(select(func.avg(cast(Grade.value, Float))).where(Grade.student_id == student_id))
    return float(v) if v is not None else None


async def attendance_stats(s: AsyncSession, student_id: int) -> tuple[int, int]:
    total = await s.scalar(select(func.count()).select_from(Attendance).where(Attendance.student_id == student_id)) or 0
    present = await s.scalar(
        select(func.count()).select_from(Attendance).where(Attendance.student_id == student_id, Attendance.present.is_(True))
    ) or 0
    return present, total


async def points(s: AsyncSession, user_id: int) -> int:
    return int(await s.scalar(select(func.coalesce(func.sum(Achievement.points), 0)).where(Achievement.user_id == user_id)) or 0)


async def leaderboard(s: AsyncSession, limit: int = 10, class_id: int | None = None) -> list[tuple[User, int]]:
    total = func.sum(Achievement.points).label("p")
    q = select(User, total).join(Achievement, Achievement.user_id == User.id).where(User.role == Role.STUDENT.value)
    if class_id is not None:
        q = q.where(User.class_id == class_id)
    rows = (await s.execute(q.group_by(User.id).having(total > 0).order_by(desc("p")).limit(limit))).all()
    return [(u, int(p)) for u, p in rows]


def badge(pts: int) -> str:
    if pts >= 50:
        return "🥇 Oltin"
    if pts >= 25:
        return "🥈 Kumush"
    if pts >= 10:
        return "🥉 Bronza"
    return "🌱 Boshlovchi"
