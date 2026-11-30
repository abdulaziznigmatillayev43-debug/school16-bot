from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models import Schedule
from src.utils.common import WEEKDAYS


async def set_day(s: AsyncSession, cid: int, wd: int, text: str | None) -> None:
    row = await s.scalar(select(Schedule).where(Schedule.class_id == cid, Schedule.weekday == wd))
    if not text:
        if row:
            await s.delete(row)
    elif row:
        row.text = text[:3000]
    else:
        s.add(Schedule(class_id=cid, weekday=wd, text=text[:3000]))
    await s.flush()


async def set_week(s: AsyncSession, cid: int, parsed: dict[int, str]) -> None:
    for wd, text in parsed.items():
        if 0 <= wd <= 5:
            await set_day(s, cid, wd, text)


async def get_week(s: AsyncSession, cid: int) -> dict[int, str]:
    rows = (await s.scalars(select(Schedule).where(Schedule.class_id == cid))).all()
    return {r.weekday: r.text for r in rows}


async def copy_day(s: AsyncSession, cid: int, src: int, targets: list[int]) -> bool:
    week = await get_week(s, cid)
    if src not in week:
        return False
    for wd in targets:
        if wd != src:
            await set_day(s, cid, wd, week[src])
    return True


async def copy_class(s: AsyncSession, src_cid: int, dst_cid: int) -> int:
    week = await get_week(s, src_cid)
    for wd, text in week.items():
        await set_day(s, dst_cid, wd, text)
    return len(week)


def week_text(week: dict[int, str]) -> str:
    from html import escape

    return "\n\n".join(
        f"📅 <b>{WEEKDAYS[i]}</b>\n" + (escape(week[i]) if i in week else "<i>—</i>") for i in range(6)
    )
