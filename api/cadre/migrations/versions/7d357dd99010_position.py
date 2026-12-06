"""position

Revision ID: 7d357dd99010
Revises: a542b4e82ae1
Create Date: 2026-12-06 16:32:41.126262
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "7d357dd99010"
down_revision: str | Sequence[str] | None = "a542b4e82ae1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "position",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("position_type_code", sa.Text(), nullable=True),
        sa.Column("territory_id", sa.Integer(), nullable=False),
        sa.Column("body_id", sa.Integer(), nullable=True),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("expected_size", sa.Integer(), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["body_id"], ["body.id"], name=op.f("fk_position_body_id_body")
        ),
        sa.ForeignKeyConstraint(
            ["position_type_code"],
            ["position_type.code"],
            name=op.f("fk_position_position_type_code_position_type"),
        ),
        sa.ForeignKeyConstraint(
            ["territory_id"],
            ["territory.id"],
            name=op.f("fk_position_territory_id_territory"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_position")),
    )
    op.create_index(op.f("ix_position_body_id"), "position", ["body_id"], unique=False)
    op.create_index(
        op.f("ix_position_position_type_code"),
        "position",
        ["position_type_code"],
        unique=False,
    )
    op.create_index(
        op.f("ix_position_territory_id"), "position", ["territory_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_position_territory_id"), table_name="position")
    op.drop_index(op.f("ix_position_position_type_code"), table_name="position")
    op.drop_index(op.f("ix_position_body_id"), table_name="position")
    op.drop_table("position")
