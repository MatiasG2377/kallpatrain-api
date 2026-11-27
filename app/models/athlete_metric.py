import enum
import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.user_profile import _enum_values

if TYPE_CHECKING:
    from app.models.user import User


class MetricType(str, enum.Enum):
    WEIGHT_KG = "weight_kg"
    BODY_FAT_PCT = "body_fat_pct"
    RESTING_HR = "resting_hr"
    MAX_HR = "max_hr"
    BEST_5K_SECONDS = "best_5k_seconds"
    BEST_10K_SECONDS = "best_10k_seconds"
    EASY_PACE_SEC_KM = "easy_pace_sec_km"
    WEEKLY_RUN_KM = "weekly_run_km"
    SQUAT_1RM_KG = "squat_1rm_kg"
    DEADLIFT_1RM_KG = "deadlift_1rm_kg"
    BENCH_1RM_KG = "bench_1rm_kg"
    VO2_MAX = "vo2_max"


class MetricSource(str, enum.Enum):
    ONBOARDING = "onboarding"
    MANUAL = "manual"
    SESSION = "session"
    WEARABLE = "wearable"


class AthleteMetric(Base):
    """Métricas de rendimiento y marcas base del usuario."""

    __tablename__ = "athlete_metrics"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    metric_type: Mapped[MetricType] = mapped_column(
        Enum(MetricType, name="metric_type", values_callable=_enum_values),
        nullable=False,
    )
    value: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    source: Mapped[MetricSource] = mapped_column(
        Enum(MetricSource, name="metric_source", values_callable=_enum_values),
        default=MetricSource.ONBOARDING,
        nullable=False,
    )
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    user: Mapped["User"] = relationship(back_populates="metrics")
