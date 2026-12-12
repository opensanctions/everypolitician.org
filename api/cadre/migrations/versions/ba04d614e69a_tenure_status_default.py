"""tenure status default

Revision ID: ba04d614e69a
Revises: ceadc7bf5956
Create Date: 2026-12-06 19:47:17.476107
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ba04d614e69a"
down_revision: str | Sequence[str] | None = "ceadc7bf5956"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("UPDATE tenure SET status = 'unknown' WHERE status IS NULL")
    op.alter_column("tenure", "status", existing_type=sa.TEXT(), nullable=False)


def downgrade() -> None:
    op.alter_column("tenure", "status", existing_type=sa.TEXT(), nullable=True)
