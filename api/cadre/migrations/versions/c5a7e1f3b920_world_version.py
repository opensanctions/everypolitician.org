"""world version

Revision ID: c5a7e1f3b920
Revises: 8b2d4e6a9c17
Create Date: 2026-12-08 12:02:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c5a7e1f3b920"
down_revision: str | Sequence[str] | None = "8b2d4e6a9c17"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "world",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_world")),
    )
    op.execute("INSERT INTO world (id, version) VALUES (1, 1)")


def downgrade() -> None:
    op.drop_table("world")
