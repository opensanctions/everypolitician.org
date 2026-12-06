"""merge tombstones

Revision ID: d41f0c2a9b7e
Revises: c97836ca326e
Create Date: 2026-12-06 23:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d41f0c2a9b7e"
down_revision: str | Sequence[str] | None = "c97836ca326e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("territory", "body", "position", "person", "tenure")


def upgrade() -> None:
    for table in TABLES:
        op.add_column(table, sa.Column("merged_into_id", sa.Integer(), nullable=True))
        op.create_foreign_key(
            op.f(f"fk_{table}_merged_into_id_{table}"),
            table,
            table,
            ["merged_into_id"],
            ["id"],
            ondelete="CASCADE",
        )


def downgrade() -> None:
    for table in TABLES:
        op.drop_constraint(
            op.f(f"fk_{table}_merged_into_id_{table}"), table, type_="foreignkey"
        )
        op.drop_column(table, "merged_into_id")
