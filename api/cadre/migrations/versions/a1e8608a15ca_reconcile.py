"""reconcile

Revision ID: a1e8608a15ca
Revises: 5a1c7e2d9b03
Create Date: 2026-12-07 23:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a1e8608a15ca"
down_revision: str | Sequence[str] | None = "5a1c7e2d9b03"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "reconcile",
        sa.Column("resource", sa.Text(), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("text", postgresql.TSVECTOR(), nullable=False),
        sa.Column("territory_ids", postgresql.ARRAY(sa.Integer()), nullable=False),
        sa.Column("adjacent", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column(
            "indexed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("resource", "key", name=op.f("pk_reconcile")),
    )
    op.create_index(
        "ix_reconcile_adjacent",
        "reconcile",
        ["adjacent"],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index(
        "ix_reconcile_territory_ids",
        "reconcile",
        ["territory_ids"],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index(
        "ix_reconcile_text", "reconcile", ["text"], unique=False, postgresql_using="gin"
    )


def downgrade() -> None:
    op.drop_index("ix_reconcile_text", table_name="reconcile", postgresql_using="gin")
    op.drop_index(
        "ix_reconcile_territory_ids", table_name="reconcile", postgresql_using="gin"
    )
    op.drop_index(
        "ix_reconcile_adjacent", table_name="reconcile", postgresql_using="gin"
    )
    op.drop_table("reconcile")
