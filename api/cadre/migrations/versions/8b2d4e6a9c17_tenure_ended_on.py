"""tenure ended_on

Revision ID: 8b2d4e6a9c17
Revises: 3f9c2b7d1e04
Create Date: 2026-12-08 12:01:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "8b2d4e6a9c17"
down_revision: str | Sequence[str] | None = "3f9c2b7d1e04"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("tenure", sa.Column("ended_on", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("tenure", "ended_on")
