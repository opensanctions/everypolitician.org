"""timestamps and territory population

Revision ID: 7d80135901a8
Revises: e02ebb983993
Create Date: 2026-12-06 15:37:33.955493
"""

from collections.abc import Sequence
from datetime import datetime

import sqlalchemy as sa
from alembic import op

revision: str = "7d80135901a8"
down_revision: str | Sequence[str] | None = "e02ebb983993"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


CHANGED = ["territory", "body_type", "position_type", "regime", "rule"]


def timestamp(name: str) -> sa.Column[datetime]:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.text("now()"),
        nullable=False,
    )


def upgrade() -> None:
    op.alter_column("record", "first_seen", new_column_name="created_at")
    op.alter_column("record", "last_seen", new_column_name="updated_at")
    op.add_column("position_type_rule", timestamp("created_at"))
    op.add_column("position_type_rule", timestamp("updated_at"))
    op.add_column("territory", sa.Column("population", sa.Integer(), nullable=True))
    for table in CHANGED:
        op.add_column(table, timestamp("changed_at"))
        op.execute(f"UPDATE {table} SET changed_at = updated_at")


def downgrade() -> None:
    for table in CHANGED:
        op.drop_column(table, "changed_at")
    op.drop_column("territory", "population")
    op.drop_column("position_type_rule", "updated_at")
    op.drop_column("position_type_rule", "created_at")
    op.alter_column("record", "updated_at", new_column_name="last_seen")
    op.alter_column("record", "created_at", new_column_name="first_seen")
