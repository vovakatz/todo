"""columns keep a saved colour

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-18
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

# Own copy of the palette: a later palette change must not alter what this migration did.
PALETTE = ("#93d2ca", "#c9b8ef", "#bcdba3", "#a9cff0", "#f2b8d4")


def upgrade() -> None:
    with op.batch_alter_table("board_columns") as batch:
        batch.add_column(sa.Column("color", sa.String(7), nullable=True))

    bind = op.get_bind()
    ids = bind.execute(sa.text("SELECT id FROM board_columns ORDER BY position, id")).scalars().all()
    for i, column_id in enumerate(ids):
        bind.execute(sa.text("UPDATE board_columns SET color = :c WHERE id = :id"),
                     {"c": PALETTE[i % len(PALETTE)], "id": column_id})

    with op.batch_alter_table("board_columns") as batch:
        batch.alter_column("color", existing_type=sa.String(7), nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("board_columns") as batch:
        batch.drop_column("color")
