"""regime model

Revision ID: 2efaecc75223
Revises: 4f81be78571d
Create Date: 2026-12-06 15:18:21.939509
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "2efaecc75223"
down_revision: str | Sequence[str] | None = "4f81be78571d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "body_type",
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("topics", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("examples", postgresql.ARRAY(sa.Text()), nullable=False),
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
        sa.PrimaryKeyConstraint("code", name=op.f("pk_body_type")),
    )
    op.create_table(
        "position_type",
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("body_type_code", sa.Text(), nullable=True),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("topics", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("examples", postgresql.ARRAY(sa.Text()), nullable=False),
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
        sa.ForeignKeyConstraint(
            ["body_type_code"],
            ["body_type.code"],
            name=op.f("fk_position_type_body_type_code_body_type"),
        ),
        sa.PrimaryKeyConstraint("code", name=op.f("pk_position_type")),
    )
    op.create_index(
        op.f("ix_position_type_body_type_code"),
        "position_type",
        ["body_type_code"],
        unique=False,
    )
    op.create_table(
        "regime",
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("issuer_id", sa.Integer(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["issuer_id"], ["territory.id"], name=op.f("fk_regime_issuer_id_territory")
        ),
        sa.PrimaryKeyConstraint("code", name=op.f("pk_regime")),
    )
    op.create_table(
        "rule",
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("regime_code", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("citation", sa.Text(), nullable=True),
        sa.Column("quote", sa.Text(), nullable=True),
        sa.Column("levels", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("min_population", sa.Integer(), nullable=True),
        sa.Column("after_office_minimum", sa.Integer(), nullable=True),
        sa.Column("max_retention", sa.Integer(), nullable=True),
        sa.Column("scope", sa.Text(), nullable=False),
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
        sa.ForeignKeyConstraint(
            ["regime_code"], ["regime.code"], name=op.f("fk_rule_regime_code_regime")
        ),
        sa.PrimaryKeyConstraint("code", name=op.f("pk_rule")),
    )
    op.create_index(op.f("ix_rule_regime_code"), "rule", ["regime_code"], unique=False)
    op.create_table(
        "position_type_rule",
        sa.Column("position_type_code", sa.Text(), nullable=False),
        sa.Column("rule_code", sa.Text(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["position_type_code"],
            ["position_type.code"],
            name=op.f("fk_position_type_rule_position_type_code_position_type"),
        ),
        sa.ForeignKeyConstraint(
            ["rule_code"],
            ["rule.code"],
            name=op.f("fk_position_type_rule_rule_code_rule"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "position_type_code", "rule_code", name=op.f("pk_position_type_rule")
        ),
    )
    op.create_index(
        op.f("ix_position_type_rule_rule_code"),
        "position_type_rule",
        ["rule_code"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_position_type_rule_rule_code"), table_name="position_type_rule"
    )
    op.drop_table("position_type_rule")
    op.drop_index(op.f("ix_rule_regime_code"), table_name="rule")
    op.drop_table("rule")
    op.drop_table("regime")
    op.drop_index(op.f("ix_position_type_body_type_code"), table_name="position_type")
    op.drop_table("position_type")
    op.drop_table("body_type")
