"""tenure

Revision ID: ceadc7bf5956
Revises: 467eabc7c66f
Create Date: 2026-12-06 19:41:14.422051
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ceadc7bf5956"
down_revision: str | Sequence[str] | None = "467eabc7c66f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "tenure",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("person_namespace", sa.Text(), nullable=False),
        sa.Column("person_key", sa.Text(), nullable=False),
        sa.Column("position_namespace", sa.Text(), nullable=False),
        sa.Column("position_key", sa.Text(), nullable=False),
        sa.Column("start_date", sa.Text(), nullable=True),
        sa.Column("end_date", sa.Text(), nullable=True),
        sa.Column("term_start", sa.Text(), nullable=True),
        sa.Column("term_end", sa.Text(), nullable=True),
        sa.Column("declaration_date", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "changed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tenure")),
    )
    op.create_index(
        "ix_tenure_person", "tenure", ["person_namespace", "person_key"], unique=False
    )
    op.create_index(
        "ix_tenure_position",
        "tenure",
        ["position_namespace", "position_key"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_tenure_position", table_name="tenure")
    op.drop_index("ix_tenure_person", table_name="tenure")
    op.drop_table("tenure")
