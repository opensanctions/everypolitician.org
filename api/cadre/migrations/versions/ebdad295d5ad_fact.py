"""fact

Revision ID: ebdad295d5ad
Revises: e47b21f43533
Create Date: 2026-12-06 20:12:32.251876
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ebdad295d5ad"
down_revision: str | Sequence[str] | None = "e47b21f43533"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "fact",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("resource", sa.Text(), nullable=False),
        sa.Column("namespace", sa.Text(), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("property", sa.Text(), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("original_value", sa.Text(), nullable=True),
        sa.Column("lang", sa.Text(), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("origin", sa.Text(), nullable=True),
        sa.Column("rank", sa.Text(), nullable=False),
        sa.Column("author", sa.Integer(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("checked_by", sa.Integer(), nullable=True),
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
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["author"], ["account.id"], name=op.f("fk_fact_author_account")
        ),
        sa.ForeignKeyConstraint(
            ["checked_by"], ["account.id"], name=op.f("fk_fact_checked_by_account")
        ),
        sa.ForeignKeyConstraint(
            ["resource", "namespace", "key"],
            ["record.resource", "record.namespace", "record.key"],
            name=op.f("fk_fact_resource_record"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fact")),
    )
    op.create_index(
        "ix_fact_record", "fact", ["resource", "namespace", "key"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_fact_record", table_name="fact")
    op.drop_table("fact")
