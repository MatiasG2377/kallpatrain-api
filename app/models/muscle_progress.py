import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class MuscleProgress(Base):
    """Progreso gamificado coherente (%) por zona muscular con registro temporal para decaimiento."""

    __tablename__ = "muscle_progress"
    __table_args__ = (
        UniqueConstraint("user_id", "muscle_group", name="uq_muscle_progress_user_zone"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    muscle_group: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    score_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2),
        default=Decimal("0.00"),
        nullable=False,
    )
    sessions_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_effective_sets: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_trained_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
