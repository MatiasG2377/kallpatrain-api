"""extend profile v2 and race events

Revision ID: c7e4a912d3b1
Revises: b4d2e9c7a1f0
Create Date: 2026-11-27 12:10:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "c7e4a912d3b1"
down_revision: Union[str, Sequence[str], None] = "b4d2e9c7a1f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

coaching_tone_enum = postgresql.ENUM(
    "motivational",
    "technical",
    "direct",
    name="coaching_tone",
    create_type=False,
)
preferred_window_enum = postgresql.ENUM(
    "morning",
    "midday",
    "afternoon",
    "evening",
    "flexible",
    name="preferred_training_window",
    create_type=False,
)
occupation_level_enum = postgresql.ENUM(
    "sedentary",
    "mixed_standing",
    "physical",
    name="occupation_activity_level",
    create_type=False,
)
nutrition_focus_enum = postgresql.ENUM(
    "balanced",
    "muscle_gain",
    "fat_loss",
    "performance",
    "unspecified",
    name="nutrition_focus",
    create_type=False,
)
race_priority_enum = postgresql.ENUM(
    "A",
    "B",
    "C",
    name="race_priority",
    create_type=False,
)
race_distance_existing_enum = postgresql.ENUM(
    "none",
    "5k",
    "10k",
    "21k",
    "42k",
    "hyrox",
    "other",
    name="race_distance",
    create_type=False,
)


def upgrade() -> None:
    """Agrega campos v2 en user_profiles y crea tabla user_race_events."""
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        coaching_tone_enum.create(bind, checkfirst=True)
        preferred_window_enum.create(bind, checkfirst=True)
        occupation_level_enum.create(bind, checkfirst=True)
        nutrition_focus_enum.create(bind, checkfirst=True)
        race_priority_enum.create(bind, checkfirst=True)

    op.add_column("user_profiles", sa.Column("training_why", sa.Text(), nullable=True))
    op.add_column("user_profiles", sa.Column("coaching_tone", coaching_tone_enum, nullable=True))
    op.add_column("user_profiles", sa.Column("years_training", sa.Integer(), nullable=True))
    op.add_column("user_profiles", sa.Column("strength_weekdays", sa.JSON(), nullable=True))
    op.add_column("user_profiles", sa.Column("running_weekdays", sa.JSON(), nullable=True))
    op.add_column(
        "user_profiles",
        sa.Column("preferred_training_window", preferred_window_enum, nullable=True),
    )
    op.add_column("user_profiles", sa.Column("timezone", sa.String(length=64), nullable=True))
    op.add_column(
        "user_profiles",
        sa.Column("avg_sleep_hours", sa.Numeric(precision=4, scale=2), nullable=True),
    )
    op.add_column("user_profiles", sa.Column("sleep_quality", sa.Integer(), nullable=True))
    op.add_column(
        "user_profiles",
        sa.Column("occupation_activity_level", occupation_level_enum, nullable=True),
    )
    op.add_column(
        "user_profiles",
        sa.Column("nutrition_focus", nutrition_focus_enum, nullable=True),
    )
    op.add_column(
        "user_profiles",
        sa.Column("dietary_restrictions", sa.String(length=255), nullable=True),
    )
    op.add_column("user_profiles", sa.Column("parq_chest_pain", sa.Boolean(), nullable=True))
    op.add_column("user_profiles", sa.Column("parq_dizziness", sa.Boolean(), nullable=True))
    op.add_column(
        "user_profiles",
        sa.Column("parq_heart_condition", sa.Boolean(), nullable=True),
    )
    op.add_column(
        "user_profiles",
        sa.Column("parq_bone_joint_issue", sa.Boolean(), nullable=True),
    )
    op.add_column("user_profiles", sa.Column("parq_medical_advice", sa.Boolean(), nullable=True))
    op.add_column(
        "user_profiles",
        sa.Column(
            "medical_clearance_required",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.add_column(
        "user_profiles",
        sa.Column("parq_completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "user_profiles",
        sa.Column("terms_accepted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "user_profiles",
        sa.Column("ai_data_consent_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "user_profiles",
        sa.Column(
            "menstrual_tracking_enabled",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.add_column(
        "user_profiles",
        sa.Column("menstrual_cycle_length_days", sa.Integer(), nullable=True),
    )
    op.add_column(
        "user_profiles",
        sa.Column("menstrual_cycle_notes", sa.String(length=255), nullable=True),
    )

    op.create_table(
        "user_race_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("event_name", sa.String(length=120), nullable=True),
        sa.Column("distance", race_distance_existing_enum, nullable=False),
        sa.Column("event_date", sa.Date(), nullable=True),
        sa.Column("priority", race_priority_enum, nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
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
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_user_race_events_user_id"),
        "user_race_events",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    """Revierte columnas v2 y tabla user_race_events."""
    op.drop_index(op.f("ix_user_race_events_user_id"), table_name="user_race_events")
    op.drop_table("user_race_events")

    for col in (
        "menstrual_cycle_notes",
        "menstrual_cycle_length_days",
        "menstrual_tracking_enabled",
        "ai_data_consent_at",
        "terms_accepted_at",
        "parq_completed_at",
        "medical_clearance_required",
        "parq_medical_advice",
        "parq_bone_joint_issue",
        "parq_heart_condition",
        "parq_dizziness",
        "parq_chest_pain",
        "dietary_restrictions",
        "nutrition_focus",
        "occupation_activity_level",
        "sleep_quality",
        "avg_sleep_hours",
        "timezone",
        "preferred_training_window",
        "running_weekdays",
        "strength_weekdays",
        "years_training",
        "coaching_tone",
        "training_why",
    ):
        op.drop_column("user_profiles", col)

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for enum_type in (
            race_priority_enum,
            nutrition_focus_enum,
            occupation_level_enum,
            preferred_window_enum,
            coaching_tone_enum,
        ):
            enum_type.drop(bind, checkfirst=True)
