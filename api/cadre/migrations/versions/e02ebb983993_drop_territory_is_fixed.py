"""drop territory is_fixed

Revision ID: e02ebb983993
Revises: 2efaecc75223
Create Date: 2026-12-06 15:24:44.775189
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e02ebb983993"
down_revision: str | Sequence[str] | None = "2efaecc75223"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("territory", "is_fixed")


def downgrade() -> None:
    op.add_column(
        "territory",
        sa.Column("is_fixed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
