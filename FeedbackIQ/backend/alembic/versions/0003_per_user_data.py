"""per-user data and upload history

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-06

Existing rows get user_id NULL, so they are not shown to anyone.
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

OWNED = ("feedback", "issues", "feature_requests", "topics")


def upgrade() -> None:
    op.create_table(
        "uploads",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("rows_added", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rows_skipped", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_uploads_user_id", "uploads", ["user_id"])

    for table in OWNED:
        op.add_column(table, sa.Column("user_id", sa.Integer(), nullable=True))
        op.create_foreign_key(f"fk_{table}_user_id", table, "users", ["user_id"], ["id"], ondelete="CASCADE")
        op.create_index(f"ix_{table}_user_id", table, ["user_id"])

    op.add_column("feedback", sa.Column("upload_id", sa.Integer(), nullable=True))
    op.create_foreign_key("fk_feedback_upload_id", "feedback", "uploads", ["upload_id"], ["id"], ondelete="CASCADE")
    op.create_index("ix_feedback_upload_id", "feedback", ["upload_id"])


def downgrade() -> None:
    op.drop_index("ix_feedback_upload_id", table_name="feedback")
    op.drop_constraint("fk_feedback_upload_id", "feedback", type_="foreignkey")
    op.drop_column("feedback", "upload_id")
    for table in reversed(OWNED):
        op.drop_index(f"ix_{table}_user_id", table_name=table)
        op.drop_constraint(f"fk_{table}_user_id", table, type_="foreignkey")
        op.drop_column(table, "user_id")
    op.drop_index("ix_uploads_user_id", table_name="uploads")
    op.drop_table("uploads")
