from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.athlete_metric import AthleteMetric, MetricSource, MetricType
from app.models.user import User
from app.models.user_profile import UnitSystem, UserProfile
from app.schemas.profile import OnboardingSummary, UserProfileUpdate
from app.services import limitation_service, metric_service, race_event_service

PARQ_FIELDS = (
    "parq_chest_pain",
    "parq_dizziness",
    "parq_heart_condition",
    "parq_bone_joint_issue",
    "parq_medical_advice",
)


class ConsentRequiredError(Exception):
    pass


def get_or_create_profile(db: Session, user: User) -> UserProfile:
    """Obtiene el perfil 1:1 del usuario o lo inicializa si aún no existe."""
    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user.id))
    if profile is not None:
        return profile

    profile = UserProfile(
        user_id=user.id,
        preferred_units=UnitSystem.METRIC,
        onboarding_step=0,
        onboarding_completed=False,
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


def update_profile(db: Session, user: User, data: UserProfileUpdate) -> UserProfile:
    """Actualiza parcialmente los campos enviados del perfil, PAR-Q y consentimientos."""
    profile = get_or_create_profile(db, user)
    updates = data.model_dump(exclude_unset=True)

    for non_null_field in (
        "preferred_units",
        "onboarding_step",
        "onboarding_completed",
        "menstrual_tracking_enabled",
    ):
        if updates.get(non_null_field) is None:
            updates.pop(non_null_field, None)

    for text_field in (
        "notes_for_ai",
        "training_why",
        "dietary_restrictions",
        "menstrual_cycle_notes",
        "timezone",
    ):
        if text_field in updates and updates[text_field] is not None:
            cleaned = updates[text_field].strip()
            updates[text_field] = cleaned or None

    accept_terms = updates.pop("accept_terms", None)
    accept_ai_data = updates.pop("accept_ai_data", None)
    now = datetime.now(UTC)

    if accept_terms is True:
        profile.terms_accepted_at = profile.terms_accepted_at or now
    elif accept_terms is False:
        profile.terms_accepted_at = None
        profile.onboarding_completed = False

    if accept_ai_data is True:
        profile.ai_data_consent_at = profile.ai_data_consent_at or now
    elif accept_ai_data is False:
        profile.ai_data_consent_at = None
        profile.onboarding_completed = False

    if "strength_weekdays" in updates and updates["strength_weekdays"] is not None:
        updates["strength_days_per_week"] = len(updates["strength_weekdays"])
    if "running_weekdays" in updates and updates["running_weekdays"] is not None:
        updates["running_days_per_week"] = len(updates["running_weekdays"])

    if updates.get("onboarding_completed") is True and (
        profile.terms_accepted_at is None or profile.ai_data_consent_at is None
    ):
        raise ConsentRequiredError(
            "Debes aceptar los términos de uso y el consentimiento de entrenamiento para finalizar."
        )

    for field, value in updates.items():
        if field == "weekly_custom_config" and hasattr(value, "model_dump"):
            setattr(profile, field, value.model_dump(mode="json"))
        else:
            setattr(profile, field, value)

    # Deriva bandera médica de seguridad y sello de PAR-Q completo.
    parq_values = [getattr(profile, field) for field in PARQ_FIELDS]
    profile.medical_clearance_required = any(val is True for val in parq_values)
    if all(val is not None for val in parq_values):
        profile.parq_completed_at = now

    if "weight_kg" in updates and profile.weight_kg is not None:
        latest_weight = db.scalar(
            select(AthleteMetric)
            .where(
                AthleteMetric.user_id == user.id,
                AthleteMetric.metric_type == MetricType.WEIGHT_KG,
            )
            .order_by(AthleteMetric.recorded_at.desc())
        )
        if latest_weight is None or latest_weight.value != profile.weight_kg:
            db.add(
                AthleteMetric(
                    user_id=user.id,
                    metric_type=MetricType.WEIGHT_KG,
                    value=profile.weight_kg,
                    unit="kg",
                    source=(
                        MetricSource.ONBOARDING
                        if not profile.onboarding_completed
                        else MetricSource.MANUAL
                    ),
                    notes="Registro automático desde perfil",
                    recorded_at=now,
                )
            )

    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


def get_onboarding_summary(db: Session, user: User) -> OnboardingSummary:
    """Retorna en una sola vista perfil, equipo, lesiones, métricas y carreras."""
    profile = get_or_create_profile(db, user)
    equipment = limitation_service.list_user_equipment(db, user)
    limitations = limitation_service.list_user_limitations(db, user, active_only=False)
    metrics = metric_service.list_user_metrics(db, user)
    race_events = race_event_service.list_user_race_events(db, user)
    return OnboardingSummary(
        profile=profile,
        equipment=equipment,
        limitations=limitations,
        metrics=metrics,
        race_events=race_events,
    )
