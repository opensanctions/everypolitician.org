"""account name

Revision ID: 5a1c7e2d9b03
Revises: d41f0c2a9b7e
Create Date: 2026-12-07 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "5a1c7e2d9b03"
down_revision: str | Sequence[str] | None = "d41f0c2a9b7e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("account", sa.Column("name", sa.Text(), nullable=True))
    op.execute("UPDATE account SET name = COALESCE(email, 'account-' || id)")
    op.alter_column("account", "name", nullable=False)


def downgrade() -> None:
    op.drop_column("account", "name")
