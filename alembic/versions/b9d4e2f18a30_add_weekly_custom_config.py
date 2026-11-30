"""Add weekly_custom_config JSON column to user_profiles.

Revision ID: b9d4e2f18a30
Revises: a7c3e1b49d20
Create Date: 2026-11-30 08:52:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b9d4e2f18a30"
down_revision: str | None = "a7c3e1b49d20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "user_profiles",
        sa.Column(
            "weekly_custom_config",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
    )


def downgrade() -> None:
    op.drop_column("user_profiles", "weekly_custom_config")
