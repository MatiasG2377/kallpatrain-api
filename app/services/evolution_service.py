from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.athlete_metric import AthleteMetric, MetricType
from app.models.user import User
from app.schemas.evolution import AthleteEvolutionSummary, MetricEvolutionSeries
from app.schemas.limitation import UserLimitationPublic
from app.schemas.metric import AthleteMetricPublic
from app.schemas.profile import UserProfilePublic
from app.schemas.race_event import RaceEventPublic
from app.services import limitation_service, profile_service, race_event_service


def get_athlete_evolution(db: Session, user: User) -> AthleteEvolutionSummary:
    """Construye la vista evolutiva del atleta agrupada por métrica, lesiones y temporada."""
    profile = profile_service.get_or_create_profile(db, user)
    stmt = (
        select(AthleteMetric)
        .where(AthleteMetric.user_id == user.id)
        .order_by(AthleteMetric.recorded_at.asc(), AthleteMetric.id.asc())
    )
    metrics = list(db.scalars(stmt).all())

    grouped: dict[MetricType, list[AthleteMetric]] = defaultdict(list)
    for item in metrics:
        grouped[item.metric_type].append(item)

    series: list[MetricEvolutionSeries] = []
    for metric_type, entries in grouped.items():
        first = entries[0]
        latest = entries[-1]
        series.append(
            MetricEvolutionSeries(
                metric_type=metric_type,
                unit=latest.unit,
                baseline_value=first.value,
                latest_value=latest.value,
                delta=latest.value - first.value,
                count=len(entries),
                points=[AthleteMetricPublic.model_validate(entry) for entry in entries],
            )
        )

    limitations = limitation_service.list_user_limitations(db, user, active_only=False)
    race_events = race_event_service.list_user_race_events(db, user)
    weekly_total = (profile.strength_days_per_week or 0) + (profile.running_days_per_week or 0)

    return AthleteEvolutionSummary(
        profile=UserProfilePublic.model_validate(profile),
        weekly_total_sessions=weekly_total,
        metric_series=series,
        limitations=[UserLimitationPublic.model_validate(lim) for lim in limitations],
        race_events=[RaceEventPublic.model_validate(race) for race in race_events],
    )
