"""Add anatomical exercise metadata, technical variant flag, and muscle_progress gamification.

Revision ID: c3e7a9d41b12
Revises: b9d4e2f18a30
Create Date: 2026-11-30 09:18:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c3e7a9d41b12"
down_revision: str | None = "b9d4e2f18a30"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("exercises", sa.Column("muscle_group", sa.String(length=48), nullable=True))
    op.create_index("ix_exercises_muscle_group", "exercises", ["muscle_group"])
    op.add_column(
        "exercises",
        sa.Column(
            "secondary_muscles",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
    )
    op.add_column("exercises", sa.Column("emphasis_region", sa.String(length=80), nullable=True))
    op.add_column(
        "exercises",
        sa.Column("difficulty_score", sa.Integer(), nullable=False, server_default="4"),
    )
    op.add_column(
        "exercises",
        sa.Column("home_friendly", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "exercises",
        sa.Column("requires_anchor", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "exercises",
        sa.Column("requires_bench", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "exercises",
        sa.Column(
            "is_technical_variant",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "exercises",
        sa.Column("tags", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
    )

    op.add_column(
        "training_sessions",
        sa.Column(
            "muscle_progress_applied",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )

    op.create_table(
        "muscle_progress",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("muscle_group", sa.String(length=32), nullable=False),
        sa.Column(
            "score_pct",
            sa.Numeric(precision=5, scale=2),
            nullable=False,
            server_default="0.00",
        ),
        sa.Column("sessions_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_effective_sets", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_trained_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "muscle_group", name="uq_muscle_progress_user_zone"),
    )
    op.create_index("ix_muscle_progress_user_id", "muscle_progress", ["user_id"])
    op.create_index("ix_muscle_progress_muscle_group", "muscle_progress", ["muscle_group"])


def downgrade() -> None:
    op.drop_index("ix_muscle_progress_muscle_group", table_name="muscle_progress")
    op.drop_index("ix_muscle_progress_user_id", table_name="muscle_progress")
    op.drop_table("muscle_progress")
    op.drop_column("training_sessions", "muscle_progress_applied")
    op.drop_column("exercises", "tags")
    op.drop_column("exercises", "is_technical_variant")
    op.drop_column("exercises", "requires_bench")
    op.drop_column("exercises", "requires_anchor")
    op.drop_column("exercises", "home_friendly")
    op.drop_column("exercises", "difficulty_score")
    op.drop_column("exercises", "emphasis_region")
    op.drop_column("exercises", "secondary_muscles")
    op.drop_index("ix_exercises_muscle_group", table_name="exercises")
    op.drop_column("exercises", "muscle_group")
