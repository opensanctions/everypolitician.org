"""position_successor

Revision ID: 949b5a45f462
Revises: 7d357dd99010
Create Date: 2026-12-06 19:34:48.074405
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "949b5a45f462"
down_revision: str | Sequence[str] | None = "7d357dd99010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "position_successor",
        sa.Column("predecessor_id", sa.Integer(), nullable=False),
        sa.Column("successor_id", sa.Integer(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["predecessor_id"],
            ["position.id"],
            name=op.f("fk_position_successor_predecessor_id_position"),
        ),
        sa.ForeignKeyConstraint(
            ["successor_id"],
            ["position.id"],
            name=op.f("fk_position_successor_successor_id_position"),
        ),
        sa.PrimaryKeyConstraint(
            "predecessor_id", "successor_id", name=op.f("pk_position_successor")
        ),
    )
    op.create_index(
        op.f("ix_position_successor_successor_id"),
        "position_successor",
        ["successor_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_position_successor_successor_id"), table_name="position_successor"
    )
    op.drop_table("position_successor")
