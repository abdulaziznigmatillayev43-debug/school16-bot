"""features: schedule, grades, attendance, events, library, olympiads, polls, quizzes, ai, 2fa

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def _ts():
    return sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


def _pk():
    return sa.Column("id", sa.Integer, primary_key=True)


def _fk(name, target):
    return sa.Column(name, sa.Integer, sa.ForeignKey(target), nullable=False)


def upgrade() -> None:
    op.add_column("users", sa.Column("class_id", sa.Integer))
    op.add_column("users", sa.Column("link_code", sa.String(8)))
    op.add_column("users", sa.Column("totp_secret", sa.String(64)))
    op.add_column("users", sa.Column("totp_enabled", sa.Boolean, nullable=False, server_default=sa.false()))
    op.add_column("users", sa.Column("admin_session_until", sa.DateTime(timezone=True)))
    op.add_column("users", sa.Column("last_seen_at", sa.DateTime(timezone=True)))
    op.create_index("ix_users_link_code", "users", ["link_code"], unique=True)
    op.add_column("announcements", sa.Column("class_id", sa.Integer))
    op.add_column("announcements", sa.Column("media_type", sa.String(10)))
    op.add_column("announcements", sa.Column("media_file_id", sa.String(255)))

    op.create_table("schedules", _pk(), _fk("class_id", "school_classes.id"),
                    sa.Column("weekday", sa.Integer, nullable=False), sa.Column("text", sa.Text, nullable=False),
                    sa.UniqueConstraint("class_id", "weekday"))
    op.create_table("grades", _pk(), _fk("student_id", "users.id"), _fk("subject_id", "subjects.id"),
                    _fk("teacher_id", "users.id"), sa.Column("value", sa.Integer, nullable=False), _ts())
    op.create_table("attendance", _pk(), _fk("student_id", "users.id"), _fk("class_id", "school_classes.id"),
                    sa.Column("day", sa.Date, nullable=False), sa.Column("present", sa.Boolean, nullable=False),
                    sa.UniqueConstraint("student_id", "day"))
    op.create_table("events", _pk(), sa.Column("title", sa.String(150), nullable=False),
                    sa.Column("body", sa.String(1000), nullable=False), sa.Column("event_date", sa.Date),
                    sa.Column("kind", sa.String(10), nullable=False, server_default="event"), _ts())
    op.create_table("library_items", _pk(), sa.Column("title", sa.String(200), nullable=False),
                    sa.Column("category", sa.String(30), nullable=False),
                    sa.Column("subject", sa.String(100), nullable=False, server_default=""),
                    sa.Column("file_id", sa.String(255), nullable=False),
                    sa.Column("file_type", sa.String(10), nullable=False), _fk("uploader_id", "users.id"), _ts())
    op.create_table("olympiads", _pk(), sa.Column("title", sa.String(150), nullable=False),
                    sa.Column("description", sa.String(1000), nullable=False), sa.Column("event_date", sa.Date),
                    sa.Column("result_text", sa.Text), _ts())
    op.create_table("olympiad_regs", _pk(), _fk("olympiad_id", "olympiads.id"), _fk("user_id", "users.id"),
                    sa.Column("cert_file_id", sa.String(255)), sa.Column("cert_type", sa.String(10)), _ts(),
                    sa.UniqueConstraint("olympiad_id", "user_id"))
    op.create_table("polls", _pk(), sa.Column("question", sa.String(300), nullable=False),
                    sa.Column("options", sa.Text, nullable=False),
                    sa.Column("is_open", sa.Boolean, nullable=False, server_default=sa.true()), _ts())
    op.create_table("poll_votes", _pk(), _fk("poll_id", "polls.id"), _fk("user_id", "users.id"),
                    sa.Column("option_idx", sa.Integer, nullable=False), sa.UniqueConstraint("poll_id", "user_id"))
    op.create_table("parent_children", _pk(), _fk("parent_id", "users.id"), _fk("student_id", "users.id"),
                    sa.UniqueConstraint("parent_id", "student_id"))
    op.create_table("achievements", _pk(), _fk("user_id", "users.id"), sa.Column("title", sa.String(150), nullable=False),
                    sa.Column("points", sa.Integer, nullable=False), _fk("awarded_by", "users.id"), _ts())
    op.create_table("notifications", _pk(), _fk("user_id", "users.id"), sa.Column("text", sa.String(500), nullable=False),
                    sa.Column("is_read", sa.Boolean, nullable=False, server_default=sa.false()), _ts())
    op.create_table("ai_logs", _pk(), _fk("user_id", "users.id"), sa.Column("mode", sa.String(20), nullable=False),
                    sa.Column("prompt", sa.Text, nullable=False), sa.Column("response", sa.Text, nullable=False), _ts())
    op.create_table("quizzes", _pk(), sa.Column("title", sa.String(150), nullable=False),
                    _fk("class_id", "school_classes.id"), _fk("creator_id", "users.id"), _ts())
    op.create_table("quiz_questions", _pk(), _fk("quiz_id", "quizzes.id"), sa.Column("text", sa.String(500), nullable=False),
                    sa.Column("options", sa.Text, nullable=False), sa.Column("correct", sa.Integer, nullable=False))
    op.create_table("quiz_results", _pk(), _fk("quiz_id", "quizzes.id"), _fk("user_id", "users.id"),
                    sa.Column("score", sa.Integer, nullable=False), sa.Column("total", sa.Integer, nullable=False), _ts(),
                    sa.UniqueConstraint("quiz_id", "user_id"))
    op.create_table("news_reactions", _pk(), _fk("announcement_id", "announcements.id"), _fk("user_id", "users.id"),
                    sa.Column("kind", sa.String(10), nullable=False),
                    sa.UniqueConstraint("announcement_id", "user_id", "kind"))


def downgrade() -> None:
    for t in ("news_reactions", "quiz_results", "quiz_questions", "quizzes", "ai_logs", "notifications", "achievements",
              "parent_children", "poll_votes", "polls", "olympiad_regs", "olympiads", "library_items", "events",
              "attendance", "grades", "schedules"):
        op.drop_table(t)
