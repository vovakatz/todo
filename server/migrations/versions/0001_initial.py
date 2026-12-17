"""initial schema and seed data

Revision ID: 0001
Revises:
Create Date: 2026-12-17
"""
import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "members",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("email", sa.String(320), nullable=False, unique=True),
        sa.Column("display_name", sa.String(200), nullable=False),
        sa.Column("avatar_url", sa.String(2000)),
        sa.Column("is_admin", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("last_login_at", sa.DateTime),
    )
    priorities = op.create_table(
        "priorities",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(50), nullable=False),
        sa.Column("rank", sa.Integer, nullable=False, unique=True),
        sa.Column("color", sa.String(20)),
        sa.Column("is_default", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    columns = op.create_table(
        "board_columns",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(50), nullable=False),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("counts_as_done", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "cards",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text),
        sa.Column("deadline", sa.Date),
        sa.Column("priority_id", sa.Integer, sa.ForeignKey("priorities.id"), nullable=False),
        sa.Column("assignee_id", sa.Integer, sa.ForeignKey("members.id")),
        sa.Column("column_id", sa.Integer, sa.ForeignKey("board_columns.id"), nullable=False),
        sa.Column("position", sa.Integer, nullable=False, server_default="0"),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("created_by_id", sa.Integer, sa.ForeignKey("members.id"), nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
        sa.Column("deleted_at", sa.DateTime),
        sa.Column("deleted_by_id", sa.Integer, sa.ForeignKey("members.id")),
    )
    op.create_index("ix_cards_group", "cards", ["column_id", "priority_id", "position"])

    op.bulk_insert(priorities, [
        {"name": "Urgent", "rank": 1, "color": "#d93025", "is_default": False},
        {"name": "High", "rank": 2, "color": "#f29900", "is_default": False},
        {"name": "Normal", "rank": 3, "color": None, "is_default": True},
        {"name": "Low", "rank": 4, "color": "#9aa0a6", "is_default": False},
    ])
    op.bulk_insert(columns, [
        {"name": "Backlog", "position": 0, "counts_as_done": False},
        {"name": "In Progress", "position": 1, "counts_as_done": False},
        {"name": "Done", "position": 2, "counts_as_done": True},
    ])


def downgrade() -> None:
    op.drop_index("ix_cards_group", table_name="cards")
    op.drop_table("cards")
    op.drop_table("board_columns")
    op.drop_table("priorities")
    op.drop_table("members")
