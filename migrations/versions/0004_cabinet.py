"""shaxsiy kabinet (login) va sertifikatlar

Revision ID: 0004
Revises: 0003
"""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("cabinet_login", sa.String(32)))
    op.add_column("users", sa.Column("cabinet_hash", sa.String(200)))
    op.add_column("users", sa.Column("cabinet_session_until", sa.DateTime(timezone=True)))
    op.add_column("users", sa.Column("cabinet_fails", sa.Integer, nullable=False, server_default="0"))
    op.add_column("users", sa.Column("cabinet_locked_until", sa.DateTime(timezone=True)))
    op.create_index("ix_users_cabinet_login", "users", ["cabinet_login"], unique=True)
    op.create_table(
        "certificates",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("number", sa.String(24), nullable=False),
        sa.Column("file_id", sa.String(255)),
        sa.Column("file_type", sa.String(10)),
        sa.Column("issued_by", sa.Integer, sa.ForeignKey("users.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_certificates_number", "certificates", ["number"], unique=True)


def downgrade() -> None:
    op.drop_table("certificates")
    op.drop_index("ix_users_cabinet_login", "users")
    for col in ("cabinet_locked_until", "cabinet_fails", "cabinet_session_until", "cabinet_hash", "cabinet_login"):
        op.drop_column("users", col)
