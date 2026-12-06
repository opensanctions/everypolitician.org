"""position page author and unique account secret

Revision ID: e47b21f43533
Revises: ba04d614e69a
Create Date: 2026-12-06 20:07:39.128680
"""

from collections.abc import Sequence

from alembic import op

revision: str = "e47b21f43533"
down_revision: str | Sequence[str] | None = "ba04d614e69a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("position_page", "created_by", new_column_name="author")
    op.execute(
        "ALTER TABLE position_page RENAME CONSTRAINT "
        "fk_position_page_created_by_account TO fk_position_page_author_account"
    )
    op.create_unique_constraint(op.f("uq_account_secret"), "account", ["secret"])


def downgrade() -> None:
    op.drop_constraint(op.f("uq_account_secret"), "account", type_="unique")
    op.execute(
        "ALTER TABLE position_page RENAME CONSTRAINT "
        "fk_position_page_author_account TO fk_position_page_created_by_account"
    )
    op.alter_column("position_page", "author", new_column_name="created_by")
