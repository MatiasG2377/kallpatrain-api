from datetime import UTC, datetime
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.athlete_metric import AthleteMetric
from app.models.user import User
from app.schemas.metric import AthleteMetricCreate


class MetricNotFoundError(Exception):
    pass


def list_user_metrics(db: Session, user: User) -> list[AthleteMetric]:
    """Lista las métricas del usuario ordenadas de la más reciente a la más antigua."""
    stmt = (
        select(AthleteMetric)
        .where(AthleteMetric.user_id == user.id)
        .order_by(AthleteMetric.recorded_at.desc(), AthleteMetric.id.desc())
    )
    return list(db.scalars(stmt).all())


def create_user_metric(db: Session, user: User, data: AthleteMetricCreate) -> AthleteMetric:
    """Registra una métrica de rendimiento para el usuario."""
    metric = AthleteMetric(
        user_id=user.id,
        metric_type=data.metric_type,
        value=data.value,
        unit=data.unit.strip(),
        source=data.source,
        notes=data.notes.strip() if data.notes else None,
        recorded_at=data.recorded_at or datetime.now(UTC),
    )

    db.add(metric)
    db.commit()
    db.refresh(metric)
    return metric


def delete_user_metric(db: Session, user: User, metric_id: uuid.UUID) -> None:
    """Elimina una métrica perteneciente al usuario autenticado."""
    metric = db.scalar(
        select(AthleteMetric).where(
            AthleteMetric.id == metric_id,
            AthleteMetric.user_id == user.id,
        )
    )
    if metric is None:
        raise MetricNotFoundError("No encontramos esa métrica registrada.")

    db.delete(metric)
    db.commit()
