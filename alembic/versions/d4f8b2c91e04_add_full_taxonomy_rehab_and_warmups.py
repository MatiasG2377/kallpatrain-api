"""Add multi-category taxonomy, rehab metadata, and warmup_templates table.

Revision ID: d4f8b2c91e04
Revises: c3e7a9d41b12
Create Date: 2026-11-30 09:28:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d4f8b2c91e04"
down_revision: str | None = "c3e7a9d41b12"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("exercises", sa.Column("body_region", sa.String(length=48), nullable=True))
    op.create_index("ix_exercises_body_region", "exercises", ["body_region"])
    op.add_column(
        "exercises",
        sa.Column("subgroups", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
    )
    op.add_column(
        "exercises",
        sa.Column(
            "library_categories",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
    )
    op.add_column(
        "exercises",
        sa.Column(
            "impact_level",
            sa.String(length=16),
            nullable=False,
            server_default="low",
        ),
    )
    op.add_column(
        "exercises",
        sa.Column(
            "rehabilitation",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column("exercises", sa.Column("rehabilitation_phase", sa.Integer(), nullable=True))
    op.add_column(
        "exercises",
        sa.Column(
            "rehabilitation_goals",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
    )
    op.add_column(
        "exercises",
        sa.Column(
            "injury_conditions",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
    )
    op.add_column(
        "exercises",
        sa.Column(
            "requires_supervision",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "exercises",
        sa.Column("sport_tags", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
    )
    op.add_column("exercises", sa.Column("ramp_phase", sa.String(length=8), nullable=True))
    op.add_column("exercises", sa.Column("common_mistakes", sa.Text(), nullable=True))
    op.add_column("exercises", sa.Column("symptom_response", sa.Text(), nullable=True))

    op.create_table(
        "warmup_templates",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("target_activity", sa.String(length=48), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("blocks", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("safety_notes", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
    )
    op.create_index("ix_warmup_templates_slug", "warmup_templates", ["slug"])


def downgrade() -> None:
    op.drop_index("ix_warmup_templates_slug", table_name="warmup_templates")
    op.drop_table("warmup_templates")
    op.drop_column("exercises", "symptom_response")
    op.drop_column("exercises", "common_mistakes")
    op.drop_column("exercises", "ramp_phase")
    op.drop_column("exercises", "sport_tags")
    op.drop_column("exercises", "requires_supervision")
    op.drop_column("exercises", "injury_conditions")
    op.drop_column("exercises", "rehabilitation_goals")
    op.drop_column("exercises", "rehabilitation_phase")
    op.drop_column("exercises", "rehabilitation")
    op.drop_column("exercises", "impact_level")
    op.drop_column("exercises", "library_categories")
    op.drop_column("exercises", "subgroups")
    op.drop_index("ix_exercises_body_region", table_name="exercises")
    op.drop_column("exercises", "body_region")
