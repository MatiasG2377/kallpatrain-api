"""add backoffice exercises upcoming_races and ai_agents

Revision ID: d9f1b8e24a03
Revises: c7e4a912d3b1
Create Date: 2026-11-27 12:38:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "d9f1b8e24a03"
down_revision: Union[str, Sequence[str], None] = "c7e4a912d3b1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

exercise_category_enum = postgresql.ENUM(
    "strength",
    "running",
    "ramp",
    "rehab",
    "core",
    name="exercise_category",
    create_type=False,
)
movement_pattern_enum = postgresql.ENUM(
    "squat",
    "hinge",
    "push",
    "pull",
    "unilateral",
    "locomotion",
    "mobility",
    "core",
    "carry",
    name="movement_pattern",
    create_type=False,
)
experience_level_existing_enum = postgresql.ENUM(
    "beginner",
    "intermediate",
    "advanced",
    name="experience_level",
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
agent_trigger_action_enum = postgresql.ENUM(
    "on_onboarding_complete",
    "on_generate_weekly_plan",
    "on_pain_report",
    "on_workout_complete",
    "on_chat_coach",
    "manual",
    name="agent_trigger_action",
    create_type=False,
)


def upgrade() -> None:
    """Crea tablas exercises, upcoming_races y ai_agents."""
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        exercise_category_enum.create(bind, checkfirst=True)
        movement_pattern_enum.create(bind, checkfirst=True)
        agent_trigger_action_enum.create(bind, checkfirst=True)

    op.create_table(
        "exercises",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("category", exercise_category_enum, nullable=False),
        sa.Column("movement_pattern", movement_pattern_enum, nullable=False),
        sa.Column("difficulty", experience_level_existing_enum, nullable=False),
        sa.Column("primary_muscles", sa.JSON(), nullable=False),
        sa.Column("equipment_ids", sa.JSON(), nullable=False),
        sa.Column("contraindicated_injury_ids", sa.JSON(), nullable=False),
        sa.Column("cues", sa.Text(), nullable=True),
        sa.Column("video_url", sa.String(length=255), nullable=True),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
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
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_exercises_slug"), "exercises", ["slug"], unique=True)

    op.create_table(
        "upcoming_races",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=140), nullable=False),
        sa.Column("city", sa.String(length=100), nullable=True),
        sa.Column("country", sa.String(length=80), nullable=True),
        sa.Column("altitude_meters", sa.Integer(), nullable=True),
        sa.Column("distance", race_distance_existing_enum, nullable=False),
        sa.Column("race_date", sa.Date(), nullable=True),
        sa.Column("registration_url", sa.String(length=255), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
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
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_upcoming_races_slug"), "upcoming_races", ["slug"], unique=True)

    op.create_table(
        "ai_agents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("role_description", sa.String(length=255), nullable=False),
        sa.Column("trigger_action", agent_trigger_action_enum, nullable=False),
        sa.Column("model_name", sa.String(length=80), nullable=False),
        sa.Column("temperature", sa.Numeric(precision=3, scale=2), nullable=False),
        sa.Column("max_tokens", sa.Integer(), nullable=False),
        sa.Column("system_prompt", sa.Text(), nullable=False),
        sa.Column("prompt_template", sa.Text(), nullable=False),
        sa.Column("allowed_tools", sa.JSON(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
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
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_ai_agents_key"), "ai_agents", ["key"], unique=True)


def downgrade() -> None:
    """Elimina tablas de backoffice y sus enums."""
    op.drop_index(op.f("ix_ai_agents_key"), table_name="ai_agents")
    op.drop_table("ai_agents")
    op.drop_index(op.f("ix_upcoming_races_slug"), table_name="upcoming_races")
    op.drop_table("upcoming_races")
    op.drop_index(op.f("ix_exercises_slug"), table_name="exercises")
    op.drop_table("exercises")

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for enum_type in (
            agent_trigger_action_enum,
            movement_pattern_enum,
            exercise_category_enum,
        ):
            enum_type.drop(bind, checkfirst=True)
