import uuid

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.race_event import RacePriority, UserRaceEvent
from app.models.user import User
from app.models.user_profile import RaceDistance
from app.schemas.race_event import RaceEventCreate, RaceEventUpdate
from app.services import profile_service


class RaceEventNotFoundError(Exception):
    pass


def list_user_race_events(db: Session, user: User) -> list[UserRaceEvent]:
    """Lista las carreras de temporada ordenadas por prioridad y fecha."""
    stmt = (
        select(UserRaceEvent)
        .where(UserRaceEvent.user_id == user.id)
        .order_by(
            UserRaceEvent.priority.asc(),
            UserRaceEvent.event_date.asc().nulls_last(),
            UserRaceEvent.created_at.asc(),
        )
    )
    return list(db.scalars(stmt).all())


def _demote_other_primary_races(
    db: Session,
    user: User,
    *,
    exclude_race_id: uuid.UUID | None = None,
) -> None:
    """Garantiza que exista como máximo una carrera con prioridad A por usuario."""
    stmt = (
        update(UserRaceEvent)
        .where(
            UserRaceEvent.user_id == user.id,
            UserRaceEvent.priority == RacePriority.A,
        )
        .values(priority=RacePriority.B)
    )
    if exclude_race_id is not None:
        stmt = stmt.where(UserRaceEvent.id != exclude_race_id)
    db.execute(stmt)


def _sync_primary_race_to_profile(db: Session, user: User) -> None:
    events = list_user_race_events(db, user)
    profile = profile_service.get_or_create_profile(db, user)
    primary = next((e for e in events if e.priority == RacePriority.A), None) or (
        events[0] if events else None
    )
    if primary is not None:
        profile.target_race_distance = primary.distance
        profile.target_race_date = primary.event_date
    else:
        profile.target_race_distance = RaceDistance.NONE
        profile.target_race_date = None
    db.add(profile)
    db.commit()


def create_user_race_event(
    db: Session,
    user: User,
    data: RaceEventCreate,
) -> UserRaceEvent:
    """Registra una nueva carrera de temporada para el usuario."""
    if data.priority == RacePriority.A:
        _demote_other_primary_races(db, user)

    event = UserRaceEvent(
        user_id=user.id,
        event_name=data.event_name.strip() if data.event_name else None,
        distance=data.distance,
        event_date=data.event_date,
        priority=data.priority,
        notes=data.notes.strip() if data.notes else None,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    _sync_primary_race_to_profile(db, user)
    return event


def update_user_race_event(
    db: Session,
    user: User,
    race_id: uuid.UUID,
    data: RaceEventUpdate,
) -> UserRaceEvent:
    """Actualiza parcialmente una carrera propia."""
    event = db.scalar(
        select(UserRaceEvent).where(
            UserRaceEvent.id == race_id,
            UserRaceEvent.user_id == user.id,
        )
    )
    if event is None:
        raise RaceEventNotFoundError("No encontramos la carrera seleccionada.")

    updates = data.model_dump(exclude_unset=True)
    if updates.get("priority") == RacePriority.A:
        _demote_other_primary_races(db, user, exclude_race_id=event.id)

    if "event_name" in updates:
        raw_name = updates["event_name"]
        updates["event_name"] = raw_name.strip() if raw_name else None
    if "notes" in updates:
        raw_notes = updates["notes"]
        updates["notes"] = raw_notes.strip() if raw_notes else None

    for field, value in updates.items():
        setattr(event, field, value)

    db.add(event)
    db.commit()
    db.refresh(event)
    _sync_primary_race_to_profile(db, user)
    return event


def delete_user_race_event(
    db: Session,
    user: User,
    race_id: uuid.UUID,
) -> None:
    """Elimina una carrera perteneciente al usuario autenticado."""
    event = db.scalar(
        select(UserRaceEvent).where(
            UserRaceEvent.id == race_id,
            UserRaceEvent.user_id == user.id,
        )
    )
    if event is None:
        raise RaceEventNotFoundError("No encontramos la carrera seleccionada.")

    db.delete(event)
    db.commit()
    _sync_primary_race_to_profile(db, user)
