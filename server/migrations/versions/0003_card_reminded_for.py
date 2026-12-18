"""cards remember which deadline a reminder was sent for

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-18
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("cards", sa.Column("reminded_for", sa.Date, nullable=True))


def downgrade() -> None:
    op.drop_column("cards", "reminded_for")
