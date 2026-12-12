"""account disabled, data-viewer

Revision ID: 9e3c5a7b2d14
Revises: 7d4e2a9c1b56
Create Date: 2026-12-12 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "9e3c5a7b2d14"
down_revision: str | Sequence[str] | None = "7d4e2a9c1b56"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "account",
        sa.Column(
            "disabled", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
    )
    op.execute(
        "UPDATE account SET roles = array_replace(roles, 'visitor', 'data-viewer')"
    )
    # Reads close to callers without data-viewer; accounts that read through
    # anonymous's permissions until now keep reading.
    op.execute(
        "UPDATE account SET roles = array_append(roles, 'data-viewer') "
        "WHERE NOT roles && '{admin,data-viewer}'"
    )
    op.alter_column("account", "roles", server_default=sa.text("'{data-viewer}'"))


def downgrade() -> None:
    op.alter_column("account", "roles", server_default=sa.text("'{visitor}'"))
    op.execute(
        "UPDATE account SET roles = array_replace(roles, 'data-viewer', 'visitor')"
    )
    op.drop_column("account", "disabled")
