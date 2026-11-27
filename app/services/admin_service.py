import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.ai_agent import AiAgent
from app.models.athlete_metric import AthleteMetric
from app.models.equipment import Equipment
from app.models.exercise import Exercise, ExerciseCategory
from app.models.limitation import InjuryTag, UserLimitation
from app.models.upcoming_race import UpcomingRace
from app.models.user import User, UserRole
from app.models.user_profile import ExperienceLevel, UserProfile
from app.schemas.admin import (
    AdminOverviewStats,
    AdminUserDetail,
    AdminUserListItem,
    AiAgentCreate,
    AiAgentPreviewResponse,
    AiAgentUpdate,
    EquipmentCreate,
    EquipmentUpdate,
    ExerciseCreate,
    ExerciseUpdate,
    InjuryTagCreate,
    InjuryTagUpdate,
    UpcomingRaceCreate,
    UpcomingRaceUpdate,
)
from app.services import limitation_service, profile_service


class ResourceConflictError(Exception):
    pass


class ResourceNotFoundError(Exception):
    pass


class InvalidReferenceError(Exception):
    pass


class SelfRoleChangeError(Exception):
    pass


class _SafeDict(dict[str, str]):
    def __missing__(self, key: str) -> str:
        return f"{{{key}}}"


def get_overview_stats(db: Session) -> AdminOverviewStats:
    total_users = db.scalar(select(func.count(User.id))) or 0
    active_users = (
        db.scalar(select(func.count(User.id)).where(User.is_active.is_(True))) or 0
    )
    onboarded_users = (
        db.scalar(
            select(func.count(UserProfile.id)).where(
                UserProfile.onboarding_completed.is_(True)
            )
        )
        or 0
    )
    medical_alerts = (
        db.scalar(
            select(func.count(UserProfile.id)).where(
                UserProfile.medical_clearance_required.is_(True)
            )
        )
        or 0
    )
    total_exercises = db.scalar(select(func.count(Exercise.id))) or 0
    active_exercises = (
        db.scalar(select(func.count(Exercise.id)).where(Exercise.is_active.is_(True)))
        or 0
    )
    upcoming_races_count = (
        db.scalar(
            select(func.count(UpcomingRace.id)).where(UpcomingRace.is_active.is_(True))
        )
        or 0
    )
    active_agents = (
        db.scalar(select(func.count(AiAgent.id)).where(AiAgent.is_active.is_(True))) or 0
    )

    return AdminOverviewStats(
        total_users=total_users,
        active_users=active_users,
        onboarded_users=onboarded_users,
        medical_alerts_users=medical_alerts,
        total_exercises=total_exercises,
        active_exercises=active_exercises,
        upcoming_races_count=upcoming_races_count,
        active_ai_agents_count=active_agents,
    )


def list_admin_users(db: Session, search: str | None = None) -> list[AdminUserListItem]:
    stmt = select(User).order_by(User.created_at.desc())
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        stmt = stmt.where((User.email.ilike(pattern)) | (User.full_name.ilike(pattern)))
    users = list(db.scalars(stmt).all())
    profiles = {
        p.user_id: p for p in db.scalars(select(UserProfile)).all()
    }
    items: list[AdminUserListItem] = []
    for u in users:
        p = profiles.get(u.id)
        items.append(
            AdminUserListItem(
                id=u.id,
                email=u.email,
                full_name=u.full_name,
                role=u.role,
                is_active=u.is_active,
                created_at=u.created_at,
                updated_at=u.updated_at,
                onboarding_completed=p.onboarding_completed if p else False,
                onboarding_step=p.onboarding_step if p else 0,
                medical_clearance_required=p.medical_clearance_required if p else False,
                primary_goal=p.primary_goal.value if p and p.primary_goal else None,
            )
        )
    return items


def get_admin_user_detail(db: Session, user_id: uuid.UUID) -> AdminUserDetail:
    user = db.get(User, user_id)
    if user is None:
        raise ResourceNotFoundError("No encontramos el usuario solicitado.")
    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user.id))
    eq_names = [eq.name for eq in limitation_service.list_user_equipment(db, user)]
    active_lims = len(
        limitation_service.list_user_limitations(db, user, active_only=True)
    )
    metrics_count = (
        db.scalar(
            select(func.count(AthleteMetric.id)).where(AthleteMetric.user_id == user.id)
        )
        or 0
    )
    return AdminUserDetail(
        user=user,
        profile=profile,
        equipment_names=eq_names,
        active_limitations_count=active_lims,
        metrics_count=metrics_count,
    )


def update_user_role(
    db: Session,
    *,
    target_user_id: uuid.UUID,
    role: UserRole,
    actor: User,
) -> User:
    if target_user_id == actor.id and role != UserRole.ADMIN:
        raise SelfRoleChangeError("No puedes quitarte tus propios permisos de administrador.")
    user = db.get(User, target_user_id)
    if user is None:
        raise ResourceNotFoundError("No encontramos el usuario solicitado.")
    user.role = role
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


# --- Catálogos ---
def list_all_equipment(db: Session) -> list[Equipment]:
    return list(
        db.scalars(select(Equipment).order_by(Equipment.category, Equipment.name)).all()
    )


def create_equipment(db: Session, data: EquipmentCreate) -> Equipment:
    slug = data.slug.strip().lower()
    if db.scalar(select(Equipment).where(Equipment.slug == slug)) is not None:
        raise ResourceConflictError("Ya existe un equipo registrado con ese identificador.")
    item = Equipment(
        slug=slug,
        name=data.name.strip(),
        category=data.category,
        is_active=data.is_active,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def update_equipment(db: Session, eq_id: int, data: EquipmentUpdate) -> Equipment:
    item = db.get(Equipment, eq_id)
    if item is None:
        raise ResourceNotFoundError("No encontramos el equipo seleccionado.")
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(item, field, value.strip() if isinstance(value, str) else value)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def list_all_injuries(db: Session) -> list[InjuryTag]:
    return list(
        db.scalars(
            select(InjuryTag).order_by(InjuryTag.body_region, InjuryTag.name)
        ).all()
    )


def create_injury_tag(db: Session, data: InjuryTagCreate) -> InjuryTag:
    slug = data.slug.strip().lower()
    if db.scalar(select(InjuryTag).where(InjuryTag.slug == slug)) is not None:
        raise ResourceConflictError("Ya existe una molestia registrada con ese identificador.")
    tag = InjuryTag(
        slug=slug,
        name=data.name.strip(),
        body_region=data.body_region.strip().lower(),
        is_active=data.is_active,
    )
    db.add(tag)
    db.commit()
    db.refresh(tag)
    return tag


def update_injury_tag(db: Session, tag_id: int, data: InjuryTagUpdate) -> InjuryTag:
    tag = db.get(InjuryTag, tag_id)
    if tag is None:
        raise ResourceNotFoundError("No encontramos la lesión seleccionada.")
    for field, value in data.model_dump(exclude_unset=True).items():
        if field == "body_region" and isinstance(value, str):
            value = value.strip().lower()
        elif isinstance(value, str):
            value = value.strip()
        setattr(tag, field, value)
    db.add(tag)
    db.commit()
    db.refresh(tag)
    return tag


# --- Ejercicios ---
def _validate_exercise_refs(
    db: Session,
    *,
    equipment_ids: list[int] | None,
    injury_ids: list[int] | None,
) -> tuple[list[int], list[int]]:
    eq_unique = list(dict.fromkeys(equipment_ids or []))
    inj_unique = list(dict.fromkeys(injury_ids or []))
    if eq_unique:
        found_eq = db.scalars(select(Equipment.id).where(Equipment.id.in_(eq_unique))).all()
        if len(found_eq) != len(eq_unique):
            raise InvalidReferenceError("Uno o más equipos seleccionados ya no existen.")
    if inj_unique:
        found_inj = db.scalars(
            select(InjuryTag.id).where(InjuryTag.id.in_(inj_unique))
        ).all()
        if len(found_inj) != len(inj_unique):
            raise InvalidReferenceError("Una o más lesiones seleccionadas ya no existen.")
    return eq_unique, inj_unique


def list_exercises(
    db: Session,
    *,
    category: ExerciseCategory | None = None,
    difficulty: ExperienceLevel | None = None,
    search: str | None = None,
    active_only: bool = True,
) -> list[Exercise]:
    stmt = select(Exercise).order_by(Exercise.category, Exercise.name)
    if active_only:
        stmt = stmt.where(Exercise.is_active.is_(True))
    if category is not None:
        stmt = stmt.where(Exercise.category == category)
    if difficulty is not None:
        stmt = stmt.where(Exercise.difficulty == difficulty)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        stmt = stmt.where((Exercise.name.ilike(pattern)) | (Exercise.slug.ilike(pattern)))
    return list(db.scalars(stmt).all())


def create_exercise(db: Session, data: ExerciseCreate) -> Exercise:
    slug = data.slug.strip().lower()
    if db.scalar(select(Exercise).where(Exercise.slug == slug)) is not None:
        raise ResourceConflictError("Ya existe un ejercicio con ese identificador.")
    eq_ids, inj_ids = _validate_exercise_refs(
        db,
        equipment_ids=data.equipment_ids,
        injury_ids=data.contraindicated_injury_ids,
    )
    exercise = Exercise(
        slug=slug,
        name=data.name.strip(),
        description=data.description.strip() if data.description else None,
        category=data.category,
        movement_pattern=data.movement_pattern,
        difficulty=data.difficulty,
        primary_muscles=[m.strip() for m in data.primary_muscles if m.strip()],
        equipment_ids=eq_ids,
        contraindicated_injury_ids=inj_ids,
        cues=data.cues.strip() if data.cues else None,
        video_url=data.video_url.strip() if data.video_url else None,
        is_active=data.is_active,
    )
    db.add(exercise)
    db.commit()
    db.refresh(exercise)
    return exercise


def update_exercise(
    db: Session,
    exercise_id: uuid.UUID,
    data: ExerciseUpdate,
) -> Exercise:
    exercise = db.get(Exercise, exercise_id)
    if exercise is None:
        raise ResourceNotFoundError("No encontramos el ejercicio solicitado.")
    updates = data.model_dump(exclude_unset=True)
    if "equipment_ids" in updates or "contraindicated_injury_ids" in updates:
        eq_ids, inj_ids = _validate_exercise_refs(
            db,
            equipment_ids=updates.get("equipment_ids", exercise.equipment_ids),
            injury_ids=updates.get(
                "contraindicated_injury_ids",
                exercise.contraindicated_injury_ids,
            ),
        )
        updates["equipment_ids"] = eq_ids
        updates["contraindicated_injury_ids"] = inj_ids
    if "primary_muscles" in updates and updates["primary_muscles"] is not None:
        updates["primary_muscles"] = [
            m.strip() for m in updates["primary_muscles"] if m.strip()
        ]
    for text_field in ("name", "description", "cues", "video_url"):
        if text_field in updates and updates[text_field] is not None:
            cleaned = updates[text_field].strip()
            updates[text_field] = cleaned or None
    for field, value in updates.items():
        setattr(exercise, field, value)
    db.add(exercise)
    db.commit()
    db.refresh(exercise)
    return exercise


def delete_exercise(db: Session, exercise_id: uuid.UUID) -> None:
    exercise = db.get(Exercise, exercise_id)
    if exercise is None:
        raise ResourceNotFoundError("No encontramos el ejercicio solicitado.")
    db.delete(exercise)
    db.commit()


# --- Carreras próximas ---
def list_upcoming_races(db: Session, *, active_only: bool = True) -> list[UpcomingRace]:
    stmt = select(UpcomingRace).order_by(
        UpcomingRace.race_date.asc().nulls_last(),
        UpcomingRace.name.asc(),
    )
    if active_only:
        stmt = stmt.where(UpcomingRace.is_active.is_(True))
    return list(db.scalars(stmt).all())


def create_upcoming_race(db: Session, data: UpcomingRaceCreate) -> UpcomingRace:
    slug = data.slug.strip().lower()
    if db.scalar(select(UpcomingRace).where(UpcomingRace.slug == slug)) is not None:
        raise ResourceConflictError("Ya existe una carrera con ese identificador.")
    race = UpcomingRace(
        slug=slug,
        name=data.name.strip(),
        city=data.city.strip() if data.city else None,
        country=data.country.strip() if data.country else None,
        altitude_meters=data.altitude_meters,
        distance=data.distance,
        race_date=data.race_date,
        registration_url=data.registration_url.strip() if data.registration_url else None,
        description=data.description.strip() if data.description else None,
        is_active=data.is_active,
    )
    db.add(race)
    db.commit()
    db.refresh(race)
    return race


def update_upcoming_race(
    db: Session,
    race_id: uuid.UUID,
    data: UpcomingRaceUpdate,
) -> UpcomingRace:
    race = db.get(UpcomingRace, race_id)
    if race is None:
        raise ResourceNotFoundError("No encontramos la carrera solicitada.")
    updates = data.model_dump(exclude_unset=True)
    for text_field in ("name", "city", "country", "registration_url", "description"):
        if text_field in updates and updates[text_field] is not None:
            cleaned = updates[text_field].strip()
            updates[text_field] = cleaned or None
    for field, value in updates.items():
        setattr(race, field, value)
    db.add(race)
    db.commit()
    db.refresh(race)
    return race


def delete_upcoming_race(db: Session, race_id: uuid.UUID) -> None:
    race = db.get(UpcomingRace, race_id)
    if race is None:
        raise ResourceNotFoundError("No encontramos la carrera solicitada.")
    db.delete(race)
    db.commit()


# --- Agentes de IA ---
def list_ai_agents(db: Session) -> list[AiAgent]:
    return list(db.scalars(select(AiAgent).order_by(AiAgent.trigger_action, AiAgent.name)).all())


def create_ai_agent(db: Session, data: AiAgentCreate) -> AiAgent:
    key = data.key.strip().lower()
    if db.scalar(select(AiAgent).where(AiAgent.key == key)) is not None:
        raise ResourceConflictError("Ya existe un agente IA con esa clave única.")
    agent = AiAgent(
        key=key,
        name=data.name.strip(),
        role_description=data.role_description.strip(),
        trigger_action=data.trigger_action,
        model_name=data.model_name.strip(),
        temperature=data.temperature,
        max_tokens=data.max_tokens,
        system_prompt=data.system_prompt.strip(),
        prompt_template=data.prompt_template.strip(),
        allowed_tools=[t.strip() for t in data.allowed_tools if t.strip()],
        version=1,
        is_active=data.is_active,
    )
    db.add(agent)
    db.commit()
    db.refresh(agent)
    return agent


def update_ai_agent(
    db: Session,
    agent_id: uuid.UUID,
    data: AiAgentUpdate,
) -> AiAgent:
    agent = db.get(AiAgent, agent_id)
    if agent is None:
        raise ResourceNotFoundError("No encontramos el agente IA solicitado.")
    updates = data.model_dump(exclude_unset=True)
    prompt_changed = (
        "system_prompt" in updates and updates["system_prompt"] != agent.system_prompt
    ) or (
        "prompt_template" in updates
        and updates["prompt_template"] != agent.prompt_template
    )
    if "allowed_tools" in updates and updates["allowed_tools"] is not None:
        updates["allowed_tools"] = [
            t.strip() for t in updates["allowed_tools"] if t.strip()
        ]
    for text_field in ("name", "role_description", "model_name", "system_prompt", "prompt_template"):
        if text_field in updates and updates[text_field] is not None:
            updates[text_field] = updates[text_field].strip()
    for field, value in updates.items():
        setattr(agent, field, value)
    if prompt_changed:
        agent.version += 1
    db.add(agent)
    db.commit()
    db.refresh(agent)
    return agent


def delete_ai_agent(db: Session, agent_id: uuid.UUID) -> None:
    agent = db.get(AiAgent, agent_id)
    if agent is None:
        raise ResourceNotFoundError("No encontramos el agente IA solicitado.")
    db.delete(agent)
    db.commit()


def preview_ai_agent_prompt(
    db: Session,
    agent_id: uuid.UUID,
    *,
    user_id: uuid.UUID | None,
    fallback_user: User,
) -> AiAgentPreviewResponse:
    agent = db.get(AiAgent, agent_id)
    if agent is None:
        raise ResourceNotFoundError("No encontramos el agente IA solicitado.")

    target_user = db.get(User, user_id) if user_id else None
    if target_user is None:
        target_user = (
            db.scalar(
                select(User)
                .join(UserProfile, UserProfile.user_id == User.id)
                .where(
                    UserProfile.onboarding_completed.is_(True),
                    User.role == UserRole.USER,
                )
                .order_by(User.created_at.desc())
            )
            or db.scalar(
                select(User)
                .join(UserProfile, UserProfile.user_id == User.id)
                .where(UserProfile.onboarding_completed.is_(True))
                .order_by(User.created_at.desc())
            )
            or fallback_user
        )

    summary = profile_service.get_onboarding_summary(db, target_user)
    p = summary.profile
    exercises = list_exercises(db, active_only=True)

    variables = _SafeDict(
        {
            "athlete_name": target_user.full_name or target_user.email,
            "primary_goal": p.primary_goal.value if p.primary_goal else "general_fitness",
            "coaching_tone": p.coaching_tone.value if p.coaching_tone else "motivational",
            "training_why": p.training_why or "Sin motivación registrada",
            "strength_weekdays": ", ".join(p.strength_weekdays or []) or "sin definir",
            "running_weekdays": ", ".join(p.running_weekdays or []) or "sin definir",
            "medical_clearance": (
                "REQUIERE AUTORIZACIÓN MÉDICA" if p.medical_clearance_required else "Sin alertas PAR-Q"
            ),
            "active_limitations": ", ".join(
                f"{l.injury_tag.name} ({l.severity}, dolor {l.current_pain_level}/10)"
                for l in summary.limitations
                if l.is_active
            )
            or "Ninguna",
            "available_equipment": ", ".join(eq.name for eq in summary.equipment)
            or "Peso corporal",
            "exercises_catalog_count": str(len(exercises)),
            "exercises_sample": ", ".join(ex.name for ex in exercises[:8]) or "Sin ejercicios",
            "notes_for_ai": p.notes_for_ai or "Sin notas adicionales",
        }
    )

    return AiAgentPreviewResponse(
        agent_key=agent.key,
        version=agent.version,
        rendered_system_prompt=agent.system_prompt.format_map(variables),
        rendered_user_prompt=agent.prompt_template.format_map(variables),
        context_variables=dict(variables),
    )
