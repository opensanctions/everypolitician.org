"""person status

Revision ID: f3b8d6a2c415
Revises: c5a7e1f3b920
Create Date: 2026-12-11 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f3b8d6a2c415"
down_revision: str | Sequence[str] | None = "c5a7e1f3b920"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "person",
        sa.Column("status", sa.Text(), nullable=False, server_default="active"),
    )
    op.alter_column("person", "label", existing_type=sa.TEXT(), nullable=True)


def downgrade() -> None:
    op.execute("UPDATE person SET label = '' WHERE label IS NULL")
    op.alter_column("person", "label", existing_type=sa.TEXT(), nullable=False)
    op.drop_column("person", "status")
