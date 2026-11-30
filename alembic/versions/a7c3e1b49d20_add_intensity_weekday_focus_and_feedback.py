"""Add intensity preference, weekday focus map, and next-intensity session feedback.

Revision ID: a7c3e1b49d20
Revises: f4b2d8a19c07
Create Date: 2026-11-27 16:12:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a7c3e1b49d20"
down_revision: str | None = "f4b2d8a19c07"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()

    intensity_enum = postgresql.ENUM(
        "conservative",
        "balanced",
        "challenging",
        name="intensity_preference",
        create_type=False,
    )
    next_intensity_enum = postgresql.ENUM(
        "reduce",
        "maintain",
        "increase",
        name="next_intensity_preference",
        create_type=False,
    )

    if bind.dialect.name == "postgresql":
        intensity_enum.create(bind, checkfirst=True)
        next_intensity_enum.create(bind, checkfirst=True)

    op.add_column(
        "user_profiles",
        sa.Column(
            "intensity_preference",
            intensity_enum,
            nullable=False,
            server_default="balanced",
        ),
    )
    op.add_column(
        "user_profiles",
        sa.Column(
            "weekday_focus_map",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
    )
    op.add_column(
        "training_sessions",
        sa.Column(
            "athlete_next_intensity",
            next_intensity_enum,
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("training_sessions", "athlete_next_intensity")
    op.drop_column("user_profiles", "weekday_focus_map")
    op.drop_column("user_profiles", "intensity_preference")

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        sa.Enum(name="next_intensity_preference").drop(bind, checkfirst=True)
        sa.Enum(name="intensity_preference").drop(bind, checkfirst=True)
