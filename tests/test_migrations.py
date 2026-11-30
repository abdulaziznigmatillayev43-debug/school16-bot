import os
import subprocess
import sys
import tempfile

from sqlalchemy import create_engine, inspect

import src.models  # noqa: F401
from src.database.base import Base


def test_migrations_match_models():
    """alembic upgrade head natijasi modellar bilan bir xil jadval va ustunlarni berishi shart."""
    tmp = tempfile.mkdtemp()
    env = {**os.environ, "DATABASE_URL": f"sqlite+aiosqlite:///{tmp}/m.db"}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], env=env, check=True, capture_output=True)
    insp = inspect(create_engine(f"sqlite:///{tmp}/m.db"))
    db_tables = set(insp.get_table_names()) - {"alembic_version"}
    assert db_tables == set(Base.metadata.tables)
    for name, table in Base.metadata.tables.items():
        assert {c["name"] for c in insp.get_columns(name)} == {c.name for c in table.columns}, name
