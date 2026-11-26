import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.athlete_metric import MetricSource, MetricType


class AthleteMetricCreate(BaseModel):
    """Entrada para registrar una métrica base o de progreso del atleta."""

    metric_type: MetricType
    value: Decimal = Field(gt=Decimal("0"))
    unit: str = Field(min_length=1, max_length=20)
    source: MetricSource = MetricSource.ONBOARDING
    notes: str | None = Field(default=None, max_length=255)
    recorded_at: datetime | None = None


class AthleteMetricPublic(BaseModel):
    """Representación pública de una métrica del atleta."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    metric_type: MetricType
    value: Decimal
    unit: str
    source: MetricSource
    notes: str | None
    recorded_at: datetime
