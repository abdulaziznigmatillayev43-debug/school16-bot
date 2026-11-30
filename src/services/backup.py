import logging
import sqlite3
from datetime import datetime
from pathlib import Path

from src.config import settings

log = logging.getLogger(__name__)
BACKUP_DIR = Path("storage/backups")
KEEP = 7


def sqlite_path() -> Path | None:
    url = settings.database_url
    if not url.startswith("sqlite"):
        return None
    return Path(url.split(":///", 1)[1])


def make_backup() -> Path | None:
    """SQLite bazasining xavfsiz nusxasini yaratadi. PostgreSQL uchun None (pg_dump ishlating)."""
    src = sqlite_path()
    if src is None or not src.exists():
        return None
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    dst = BACKUP_DIR / f"school16_{datetime.now():%Y%m%d_%H%M%S}.db"
    with sqlite3.connect(src) as source, sqlite3.connect(dst) as target:
        source.backup(target)
    for old in sorted(BACKUP_DIR.glob("school16_*.db"))[:-KEEP]:
        old.unlink(missing_ok=True)
    log.info("backup yaratildi: %s", dst)
    return dst
