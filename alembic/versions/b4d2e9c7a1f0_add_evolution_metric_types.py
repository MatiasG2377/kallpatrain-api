"""add evolution metric types

Revision ID: b4d2e9c7a1f0
Revises: 8a461093d6c7
Create Date: 2026-11-27 08:45:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b4d2e9c7a1f0"
down_revision: Union[str, Sequence[str], None] = "8a461093d6c7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Agrega tipos de métrica para seguimiento de peso, composición y ritmo."""
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        with op.get_context().autocommit_block():
            op.execute("ALTER TYPE metric_type ADD VALUE IF NOT EXISTS 'weight_kg'")
            op.execute("ALTER TYPE metric_type ADD VALUE IF NOT EXISTS 'body_fat_pct'")
            op.execute("ALTER TYPE metric_type ADD VALUE IF NOT EXISTS 'easy_pace_sec_km'")


def downgrade() -> None:
    """PostgreSQL no soporta eliminar valores de ENUM sin recrear el tipo."""
    pass
