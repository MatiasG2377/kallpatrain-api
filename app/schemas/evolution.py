from decimal import Decimal

from pydantic import BaseModel

from app.models.athlete_metric import MetricType
from app.schemas.limitation import UserLimitationPublic
from app.schemas.metric import AthleteMetricPublic
from app.schemas.profile import UserProfilePublic
from app.schemas.race_event import RaceEventPublic


class MetricEvolutionSeries(BaseModel):
    """Serie cronológica de una métrica con referencia inicial, último valor y cambio."""

    metric_type: MetricType
    unit: str
    baseline_value: Decimal
    latest_value: Decimal
    delta: Decimal
    count: int
    points: list[AthleteMetricPublic]


class AthleteEvolutionSummary(BaseModel):
    """Resumen longitudinal del atleta para visualización y futuro análisis de rutinas."""

    profile: UserProfilePublic
    weekly_total_sessions: int
    metric_series: list[MetricEvolutionSeries]
    limitations: list[UserLimitationPublic]
    race_events: list[RaceEventPublic]
