"""add training plans and ai execution logs

Revision ID: f4b2d8a19c07
Revises: e3a1c7f90214
Create Date: 2026-11-27 15:08:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "f4b2d8a19c07"
down_revision: Union[str, Sequence[str], None] = "e3a1c7f90214"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

plan_status_enum = postgresql.ENUM(
    "active",
    "archived",
    "needs_clearance",
    name="plan_status",
    create_type=False,
)
session_type_enum = postgresql.ENUM(
    "strength",
    "running",
    "rehab",
    "recovery",
    "hybrid",
    name="session_type",
    create_type=False,
)
session_status_enum = postgresql.ENUM(
    "planned",
    "completed",
    "skipped",
    "adapted",
    name="session_status",
    create_type=False,
)
session_block_type_enum = postgresql.ENUM(
    "ramp",
    "main",
    "accessory",
    "rehab",
    "cardio",
    "core",
    name="session_block_type",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    plan_status_enum.create(bind, checkfirst=True)
    session_type_enum.create(bind, checkfirst=True)
    session_status_enum.create(bind, checkfirst=True)
    session_block_type_enum.create(bind, checkfirst=True)

    op.create_table(
        "training_plans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("status", plan_status_enum, server_default="active", nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("coach_summary", sa.Text(), nullable=False),
        sa.Column("safety_banner", sa.Text(), nullable=True),
        sa.Column("macro_phases", sa.JSON(), nullable=False),
        sa.Column("weekly_focus", sa.Text(), nullable=False),
        sa.Column("source_agent_key", sa.String(length=64), nullable=False),
        sa.Column("source_agent_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("generation_mode", sa.String(length=32), server_default="fallback", nullable=False),
        sa.Column("is_current", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_training_plans_user_id", "training_plans", ["user_id"])

    op.create_table(
        "training_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("plan_id", sa.Uuid(), nullable=False),
        sa.Column("week_number", sa.Integer(), server_default="1", nullable=False),
        sa.Column("weekday", sa.String(length=8), nullable=False),
        sa.Column("day_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("session_type", session_type_enum, nullable=False),
        sa.Column("title", sa.String(length=140), nullable=False),
        sa.Column("objective", sa.Text(), nullable=False),
        sa.Column("estimated_minutes", sa.Integer(), server_default="45", nullable=False),
        sa.Column("target_rpe", sa.Integer(), server_default="6", nullable=False),
        sa.Column("status", session_status_enum, server_default="planned", nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("athlete_rpe", sa.Integer(), nullable=True),
        sa.Column("athlete_pain_level", sa.Integer(), nullable=True),
        sa.Column("athlete_notes", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["plan_id"], ["training_plans.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_training_sessions_plan_id", "training_sessions", ["plan_id"])

    op.create_table(
        "training_session_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("exercise_id", sa.Uuid(), nullable=True),
        sa.Column("order_index", sa.Integer(), server_default="0", nullable=False),
        sa.Column("block_type", session_block_type_enum, server_default="main", nullable=False),
        sa.Column("sets", sa.Integer(), server_default="3", nullable=False),
        sa.Column("prescription", sa.String(length=120), nullable=False),
        sa.Column("rest_seconds", sa.Integer(), server_default="60", nullable=False),
        sa.Column("coach_note", sa.Text(), nullable=True),
        sa.Column("safety_guardrail", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["exercise_id"], ["exercises.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["session_id"], ["training_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_training_session_items_session_id", "training_session_items", ["session_id"])

    op.create_table(
        "ai_execution_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("agent_id", sa.Uuid(), nullable=True),
        sa.Column("agent_key", sa.String(length=64), nullable=False),
        sa.Column("agent_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("trigger_action", sa.String(length=48), nullable=False),
        sa.Column("model_name", sa.String(length=80), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("latency_ms", sa.Integer(), server_default="0", nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("prompt_snapshot", sa.JSON(), nullable=False),
        sa.Column("output_snapshot", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["agent_id"], ["ai_agents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ai_execution_logs_user_id", "ai_execution_logs", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_ai_execution_logs_user_id", table_name="ai_execution_logs")
    op.drop_table("ai_execution_logs")
    op.drop_index("ix_training_session_items_session_id", table_name="training_session_items")
    op.drop_table("training_session_items")
    op.drop_index("ix_training_sessions_plan_id", table_name="training_sessions")
    op.drop_table("training_sessions")
    op.drop_index("ix_training_plans_user_id", table_name="training_plans")
    op.drop_table("training_plans")

    bind = op.get_bind()
    session_block_type_enum.drop(bind, checkfirst=True)
    session_status_enum.drop(bind, checkfirst=True)
    session_type_enum.drop(bind, checkfirst=True)
    plan_status_enum.drop(bind, checkfirst=True)
