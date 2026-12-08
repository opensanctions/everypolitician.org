"""person life dates

Revision ID: 3f9c2b7d1e04
Revises: a1e8608a15ca
Create Date: 2026-12-08 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "3f9c2b7d1e04"
down_revision: str | Sequence[str] | None = "a1e8608a15ca"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("person", sa.Column("birth_date", sa.Text(), nullable=True))
    op.add_column("person", sa.Column("death_date", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("person", "death_date")
    op.drop_column("person", "birth_date")
