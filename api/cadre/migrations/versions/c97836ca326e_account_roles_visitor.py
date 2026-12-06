"""account roles visitor

Revision ID: c97836ca326e
Revises: b7e91576837d
Create Date: 2026-12-06 22:41:07.653675
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c97836ca326e"
down_revision: str | Sequence[str] | None = "b7e91576837d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("UPDATE account SET roles = '{visitor}' WHERE cardinality(roles) = 0")
    op.alter_column("account", "roles", server_default=sa.text("'{visitor}'"))
    op.create_check_constraint(
        op.f("ck_account_roles_not_empty"), "account", "cardinality(roles) > 0"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_account_roles_not_empty"), "account", type_="check")
    op.alter_column("account", "roles", server_default=sa.text("'{}'"))
