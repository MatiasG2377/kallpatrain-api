from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User
from app.models.user_profile import UnitSystem, UserProfile
from app.schemas.profile import OnboardingSummary, UserProfileUpdate
from app.services import limitation_service, metric_service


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
    """Actualiza parcialmente los campos enviados del perfil de onboarding."""
    profile = get_or_create_profile(db, user)
    updates = data.model_dump(exclude_unset=True)

    # preferred_units es NOT NULL en BD; si envían null explícito lo ignoramos o conservamos default.
    if updates.get("preferred_units") is None:
        updates.pop("preferred_units", None)
    if updates.get("onboarding_step") is None:
        updates.pop("onboarding_step", None)
    if updates.get("onboarding_completed") is None:
        updates.pop("onboarding_completed", None)

    if "notes_for_ai" in updates and updates["notes_for_ai"] is not None:
        cleaned = updates["notes_for_ai"].strip()
        updates["notes_for_ai"] = cleaned or None

    for field, value in updates.items():
        setattr(profile, field, value)

    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


def get_onboarding_summary(db: Session, user: User) -> OnboardingSummary:
    """Retorna en una sola vista perfil, equipo, limitaciones activas y métricas."""
    profile = get_or_create_profile(db, user)
    equipment = limitation_service.list_user_equipment(db, user)
    limitations = limitation_service.list_user_limitations(db, user, active_only=False)
    metrics = metric_service.list_user_metrics(db, user)
    return OnboardingSummary(
        profile=profile,
        equipment=equipment,
        limitations=limitations,
        metrics=metrics,
    )
