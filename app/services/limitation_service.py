import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload

from app.models.equipment import Equipment, UserEquipment
from app.models.limitation import InjuryTag, UserLimitation
from app.models.user import User
from app.schemas.limitation import UserLimitationCreate, UserLimitationUpdate


class InvalidEquipmentSelectionError(Exception):
    pass


class InjuryTagNotFoundError(Exception):
    pass


class LimitationNotFoundError(Exception):
    pass


def list_user_equipment(db: Session, user: User) -> list[Equipment]:
    """Lista el equipamiento poseído por el usuario."""
    stmt = (
        select(Equipment)
        .join(UserEquipment, UserEquipment.equipment_id == Equipment.id)
        .where(UserEquipment.user_id == user.id, Equipment.is_active.is_(True))
        .order_by(Equipment.category, Equipment.name)
    )
    return list(db.scalars(stmt).all())


def replace_user_equipment(
    db: Session,
    user: User,
    equipment_ids: list[int],
) -> list[Equipment]:
    """Reemplaza la selección de equipamiento del usuario validando IDs activos."""
    unique_ids = list(dict.fromkeys(equipment_ids))
    if unique_ids:
        found = list(
            db.scalars(
                select(Equipment).where(
                    Equipment.id.in_(unique_ids),
                    Equipment.is_active.is_(True),
                )
            ).all()
        )
        if len(found) != len(unique_ids):
            raise InvalidEquipmentSelectionError("Uno o más equipos seleccionados ya no están disponibles.")

    db.execute(delete(UserEquipment).where(UserEquipment.user_id == user.id))
    for eq_id in unique_ids:
        db.add(UserEquipment(user_id=user.id, equipment_id=eq_id))
    db.commit()

    return list_user_equipment(db, user)


def list_user_limitations(
    db: Session,
    user: User,
    active_only: bool = True,
) -> list[UserLimitation]:
    """Lista limitaciones reportadas por el usuario con su etiqueta anatómica."""
    stmt = (
        select(UserLimitation)
        .options(joinedload(UserLimitation.injury_tag))
        .where(UserLimitation.user_id == user.id)
    )
    if active_only:
        stmt = stmt.where(UserLimitation.is_active.is_(True))
    stmt = stmt.order_by(UserLimitation.reported_at.desc())
    return list(db.scalars(stmt).all())


def create_user_limitation(
    db: Session,
    user: User,
    data: UserLimitationCreate,
) -> UserLimitation:
    """Registra una nueva limitación física para el usuario."""
    tag = db.scalar(
        select(InjuryTag).where(
            InjuryTag.id == data.injury_tag_id,
            InjuryTag.is_active.is_(True),
        )
    )
    if tag is None:
        raise InjuryTagNotFoundError("La molestia seleccionada no está disponible.")

    notes = data.triggers_notes.strip() if data.triggers_notes else None
    now = datetime.now(UTC)
    limitation = UserLimitation(
        user_id=user.id,
        injury_tag_id=tag.id,
        severity=data.severity,
        current_pain_level=data.current_pain_level if data.is_active else 0,
        triggers_notes=notes or None,
        is_active=data.is_active,
        resolved_at=None if data.is_active else now,
    )
    db.add(limitation)
    db.commit()
    # Un cambio de molestia debe re-evaluar el plan vigente (P0 de seguridad):
    # el dolor actual no puede quedar desincronizado de las sesiones ofrecidas.
    from app.services import readiness_service

    readiness_service.reevaluate_for_user(
        db,
        user,
        agent_key="clinical_safety_gate",
        trigger_action="on_pain_report",
    )
    return db.scalar(
        select(UserLimitation)
        .options(joinedload(UserLimitation.injury_tag))
        .where(UserLimitation.id == limitation.id)
    )  # type: ignore[return-value]


def update_user_limitation(
    db: Session,
    user: User,
    limitation_id: uuid.UUID,
    data: UserLimitationUpdate,
) -> UserLimitation:
    """Actualiza severidad, dolor 0-10, notas o estado activo de una limitación propia."""
    limitation = db.scalar(
        select(UserLimitation)
        .options(joinedload(UserLimitation.injury_tag))
        .where(
            UserLimitation.id == limitation_id,
            UserLimitation.user_id == user.id,
        )
    )
    if limitation is None:
        raise LimitationNotFoundError("No encontramos esa molestia registrada.")

    updates = data.model_dump(exclude_unset=True)
    if "triggers_notes" in updates and updates["triggers_notes"] is not None:
        updates["triggers_notes"] = updates["triggers_notes"].strip() or None

    if "is_active" in updates and updates["is_active"] is not None:
        if updates["is_active"] is False and limitation.is_active:
            limitation.resolved_at = datetime.now(UTC)
        elif updates["is_active"] is True:
            limitation.resolved_at = None

    for field, value in updates.items():
        if value is not None or field == "triggers_notes":
            setattr(limitation, field, value)

    db.add(limitation)
    db.commit()
    db.refresh(limitation)
    from app.services import readiness_service

    readiness_service.reevaluate_for_user(
        db,
        user,
        agent_key="clinical_safety_gate",
        trigger_action="on_pain_report",
    )
    db.refresh(limitation)
    return limitation


def delete_user_limitation(
    db: Session,
    user: User,
    limitation_id: uuid.UUID,
) -> None:
    """Elimina una limitación propia del usuario."""
    limitation = db.scalar(
        select(UserLimitation).where(
            UserLimitation.id == limitation_id,
            UserLimitation.user_id == user.id,
        )
    )
    if limitation is None:
        raise LimitationNotFoundError("No encontramos esa molestia registrada.")

    db.delete(limitation)
    db.commit()
    from app.services import readiness_service

    readiness_service.reevaluate_for_user(
        db,
        user,
        agent_key="clinical_safety_gate",
        trigger_action="on_pain_report",
    )
