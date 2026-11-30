"""rejalashtirilgan e'lonlar va kunlik jadval o'zgarishlari

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("announcements", sa.Column("publish_at", sa.DateTime(timezone=True)))
    op.add_column("announcements", sa.Column("pushed_at", sa.DateTime(timezone=True)))
    op.create_table(
        "schedule_changes",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("class_id", sa.Integer, sa.ForeignKey("school_classes.id"), nullable=False),
        sa.Column("day", sa.Date, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.UniqueConstraint("class_id", "day"),
    )


def downgrade() -> None:
    op.drop_table("schedule_changes")
    op.drop_column("announcements", "pushed_at")
    op.drop_column("announcements", "publish_at")
