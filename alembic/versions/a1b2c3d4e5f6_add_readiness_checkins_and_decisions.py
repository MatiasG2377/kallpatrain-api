"""Add athlete check-ins, readiness decisions, and session gating.

Revision ID: a1b2c3d4e5f6
Revises: d4f8b2c91e04
Create Date: 2026-12-02 15:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a1b2c3d4e5f6"
down_revision: str | None = "d4f8b2c91e04"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


readiness_decision_enum = postgresql.ENUM(
    "go",
    "go_reduced",
    "hold_running",
    "hold_all",
    "seek_medical",
    name="readiness_decision",
    create_type=False,
)
checkin_source_enum = postgresql.ENUM(
    "daily",
    "pre_session",
    "post_session",
    name="checkin_source",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    readiness_decision_enum.create(bind, checkfirst=True)
    checkin_source_enum.create(bind, checkfirst=True)

    # Nuevo tipo de sesión para días de descanso explícito.
    op.execute("ALTER TYPE session_type ADD VALUE IF NOT EXISTS 'rest'")

    op.create_table(
        "athlete_checkins",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("plan_id", sa.Uuid(), nullable=True),
        sa.Column("session_id", sa.Uuid(), nullable=True),
        sa.Column("injury_tag_id", sa.Integer(), nullable=True),
        sa.Column("source", checkin_source_enum, nullable=False, server_default="daily"),
        sa.Column("pain_now", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("pain_24h", sa.Integer(), nullable=True),
        sa.Column("sleep_hours", sa.Float(), nullable=True),
        sa.Column("fatigue", sa.Integer(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["plan_id"], ["training_plans.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["session_id"], ["training_sessions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["injury_tag_id"], ["injury_tags.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_athlete_checkins_user_id", "athlete_checkins", ["user_id"])
    op.create_index("ix_athlete_checkins_recorded_at", "athlete_checkins", ["recorded_at"])

    op.create_table(
        "plan_decisions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("plan_id", sa.Uuid(), nullable=True),
        sa.Column("session_id", sa.Uuid(), nullable=True),
        sa.Column("decision", readiness_decision_enum, nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column(
            "agent_key",
            sa.String(length=64),
            nullable=False,
            server_default="clinical_safety_gate",
        ),
        sa.Column("agent_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("recheck_after_hours", sa.Integer(), nullable=True),
        sa.Column("supersedes_id", sa.Uuid(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["plan_id"], ["training_plans.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["session_id"], ["training_sessions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["supersedes_id"], ["plan_decisions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_plan_decisions_user_id", "plan_decisions", ["user_id"])
    op.create_index("ix_plan_decisions_created_at", "plan_decisions", ["created_at"])

    op.add_column(
        "training_sessions",
        sa.Column("readiness_decision", readiness_decision_enum, nullable=True),
    )
    op.add_column("training_sessions", sa.Column("readiness_reason", sa.Text(), nullable=True))

    op.add_column("ai_execution_logs", sa.Column("plan_id", sa.Uuid(), nullable=True))
    op.add_column("ai_execution_logs", sa.Column("session_id", sa.Uuid(), nullable=True))
    op.add_column("ai_execution_logs", sa.Column("decision_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_ai_execution_logs_plan_id",
        "ai_execution_logs",
        "training_plans",
        ["plan_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_ai_execution_logs_session_id",
        "ai_execution_logs",
        "training_sessions",
        ["session_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_ai_execution_logs_decision_id",
        "ai_execution_logs",
        "plan_decisions",
        ["decision_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_ai_execution_logs_decision_id", "ai_execution_logs", type_="foreignkey")
    op.drop_constraint("fk_ai_execution_logs_session_id", "ai_execution_logs", type_="foreignkey")
    op.drop_constraint("fk_ai_execution_logs_plan_id", "ai_execution_logs", type_="foreignkey")
    op.drop_column("ai_execution_logs", "decision_id")
    op.drop_column("ai_execution_logs", "session_id")
    op.drop_column("ai_execution_logs", "plan_id")

    op.drop_column("training_sessions", "readiness_reason")
    op.drop_column("training_sessions", "readiness_decision")

    op.drop_index("ix_plan_decisions_created_at", table_name="plan_decisions")
    op.drop_index("ix_plan_decisions_user_id", table_name="plan_decisions")
    op.drop_table("plan_decisions")

    op.drop_index("ix_athlete_checkins_recorded_at", table_name="athlete_checkins")
    op.drop_index("ix_athlete_checkins_user_id", table_name="athlete_checkins")
    op.drop_table("athlete_checkins")

    checkin_source_enum.drop(op.get_bind(), checkfirst=True)
    readiness_decision_enum.drop(op.get_bind(), checkfirst=True)
    # PostgreSQL no permite eliminar un valor de enum: 'rest' permanece en
    # session_type tras un downgrade, lo cual es inocuo para versiones antiguas.
