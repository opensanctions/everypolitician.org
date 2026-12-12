"""body

Revision ID: a542b4e82ae1
Revises: 7d80135901a8
Create Date: 2026-12-06 16:15:07.077537
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a542b4e82ae1"
down_revision: str | Sequence[str] | None = "7d80135901a8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "body",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("body_type_code", sa.Text(), nullable=True),
        sa.Column("territory_id", sa.Integer(), nullable=False),
        sa.Column("seat_id", sa.Integer(), nullable=True),
        sa.Column("parent_id", sa.Integer(), nullable=True),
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
            ["body_type_code"],
            ["body_type.code"],
            name=op.f("fk_body_body_type_code_body_type"),
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"], ["body.id"], name=op.f("fk_body_parent_id_body")
        ),
        sa.ForeignKeyConstraint(
            ["seat_id"], ["territory.id"], name=op.f("fk_body_seat_id_territory")
        ),
        sa.ForeignKeyConstraint(
            ["territory_id"],
            ["territory.id"],
            name=op.f("fk_body_territory_id_territory"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_body")),
    )
    op.create_index(
        op.f("ix_body_body_type_code"), "body", ["body_type_code"], unique=False
    )
    op.create_index(op.f("ix_body_parent_id"), "body", ["parent_id"], unique=False)
    op.create_index(
        op.f("ix_body_territory_id"), "body", ["territory_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_body_territory_id"), table_name="body")
    op.drop_index(op.f("ix_body_parent_id"), table_name="body")
    op.drop_index(op.f("ix_body_body_type_code"), table_name="body")
    op.drop_table("body")
