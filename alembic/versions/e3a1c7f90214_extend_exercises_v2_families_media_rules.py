"""extend exercises v2 families media and validation rules

Revision ID: e3a1c7f90214
Revises: d9f1b8e24a03
Create Date: 2026-11-27 14:10:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "e3a1c7f90214"
down_revision: Union[str, Sequence[str], None] = "d9f1b8e24a03"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

exercise_tracking_type_enum = postgresql.ENUM(
    "reps",
    "time_seconds",
    "distance_meters",
    "reps_and_load",
    name="exercise_tracking_type",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    exercise_tracking_type_enum.create(bind, checkfirst=True)

    op.add_column("exercises", sa.Column("family_slug", sa.String(length=80), nullable=True))
    op.add_column("exercises", sa.Column("variant_label", sa.String(length=80), nullable=True))
    op.add_column(
        "exercises",
        sa.Column("progression_level", sa.Integer(), server_default="1", nullable=False),
    )
    op.add_column(
        "exercises",
        sa.Column("regression_exercise_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "exercises",
        sa.Column("progression_exercise_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "exercises",
        sa.Column(
            "tracking_type",
            exercise_tracking_type_enum,
            server_default="reps",
            nullable=False,
        ),
    )
    op.add_column(
        "exercises",
        sa.Column("is_unilateral", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column(
        "exercises",
        sa.Column("pain_threshold_max", sa.Integer(), server_default="2", nullable=False),
    )
    op.add_column("exercises", sa.Column("safety_notes", sa.Text(), nullable=True))
    op.add_column("exercises", sa.Column("media_path", sa.String(length=255), nullable=True))

    op.create_index("ix_exercises_family_slug", "exercises", ["family_slug"])
    op.create_foreign_key(
        "fk_exercises_regression_id",
        "exercises",
        "exercises",
        ["regression_exercise_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_exercises_progression_id",
        "exercises",
        "exercises",
        ["progression_exercise_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_exercises_progression_id", "exercises", type_="foreignkey")
    op.drop_constraint("fk_exercises_regression_id", "exercises", type_="foreignkey")
    op.drop_index("ix_exercises_family_slug", table_name="exercises")

    op.drop_column("exercises", "media_path")
    op.drop_column("exercises", "safety_notes")
    op.drop_column("exercises", "pain_threshold_max")
    op.drop_column("exercises", "is_unilateral")
    op.drop_column("exercises", "tracking_type")
    op.drop_column("exercises", "progression_exercise_id")
    op.drop_column("exercises", "regression_exercise_id")
    op.drop_column("exercises", "progression_level")
    op.drop_column("exercises", "variant_label")
    op.drop_column("exercises", "family_slug")

    bind = op.get_bind()
    exercise_tracking_type_enum.drop(bind, checkfirst=True)
