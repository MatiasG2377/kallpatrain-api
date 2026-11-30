import re
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.ai_agent import AiAgent
from app.models.ai_execution_log import AiExecutionLog
from app.models.athlete_metric import AthleteMetric
from app.models.equipment import Equipment
from app.models.exercise import Exercise, ExerciseCategory, WarmupTemplate
from app.models.limitation import InjuryTag, UserLimitation
from app.models.training_plan import TrainingPlan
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
    AiExecutionLogPublic,
    EquipmentCreate,
    EquipmentUpdate,
    ExerciseCreate,
    ExerciseUpdate,
    InjuryTagCreate,
    InjuryTagUpdate,
    UpcomingRaceCreate,
    UpcomingRaceUpdate,
)
from app.services import limitation_service, profile_service, training_plan_service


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


def _validate_exercise_links(
    db: Session,
    *,
    current_id: uuid.UUID | None,
    regression_id: uuid.UUID | None,
    progression_id: uuid.UUID | None,
) -> None:
    if current_id is not None and (regression_id == current_id or progression_id == current_id):
        raise InvalidReferenceError("Un ejercicio no puede ser regresión o progresión de sí mismo.")
    if regression_id is not None and progression_id is not None and regression_id == progression_id:
        raise InvalidReferenceError(
            "La variante de regresión y la de progresión no pueden ser el mismo ejercicio."
        )
    for target_id in (regression_id, progression_id):
        if target_id is not None and db.get(Exercise, target_id) is None:
            raise InvalidReferenceError(
                "La variante de regresión o progresión seleccionada no existe."
            )


def _normalize_family_slug(raw: str | None) -> str | None:
    if raw is None:
        return None
    cleaned = re.sub(r"[^a-z0-9-]+", "-", raw.strip().lower()).strip("-")
    return cleaned or None


def save_exercise_webp_media(
    *,
    content: bytes,
    filename: str | None,
    slug_hint: str | None = None,
) -> str:
    """Valida que el archivo sea WebP válido y lo almacena en backend/media/exercises."""
    max_bytes = 10 * 1024 * 1024
    if not content:
        raise InvalidReferenceError("El archivo de clip está vacío.")
    if len(content) > max_bytes:
        raise InvalidReferenceError("El clip WebP no puede superar los 10 MB.")
    ext = (filename or "").lower().rsplit(".", 1)[-1] if filename and "." in filename else ""
    is_webp_magic = len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP"
    if ext != "webp" or not is_webp_magic:
        raise InvalidReferenceError(
            "Sube un clip animado válido en formato WebP (.webp)."
        )

    safe_prefix = _normalize_family_slug(slug_hint) or "exercise-clip"
    stored_filename = f"{safe_prefix[:48]}-{uuid.uuid4().hex[:8]}.webp"
    target_dir = get_settings().media_root_path / "exercises"
    target_dir.mkdir(parents=True, exist_ok=True)
    (target_dir / stored_filename).write_bytes(content)
    return f"/media/exercises/{stored_filename}"


def list_exercises(
    db: Session,
    *,
    category: ExerciseCategory | None = None,
    difficulty: ExperienceLevel | None = None,
    family_slug: str | None = None,
    library_category: str | None = None,
    muscle_group: str | None = None,
    search: str | None = None,
    active_only: bool = True,
) -> list[Exercise]:
    stmt = select(Exercise).order_by(
        Exercise.category,
        Exercise.family_slug.nulls_last(),
        Exercise.progression_level,
        Exercise.name,
    )
    if active_only:
        stmt = stmt.where(Exercise.is_active.is_(True))
    if category is not None:
        stmt = stmt.where(Exercise.category == category)
    if difficulty is not None:
        stmt = stmt.where(Exercise.difficulty == difficulty)
    if family_slug and family_slug.strip():
        stmt = stmt.where(Exercise.family_slug == family_slug.strip().lower())
    if muscle_group and muscle_group.strip():
        stmt = stmt.where(Exercise.muscle_group == muscle_group.strip().lower())
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            (Exercise.name.ilike(pattern))
            | (Exercise.slug.ilike(pattern))
            | (Exercise.family_slug.ilike(pattern))
            | (Exercise.variant_label.ilike(pattern))
        )
    items = list(db.scalars(stmt).all())
    if library_category and library_category.strip():
        needle = library_category.strip().lower()
        items = [ex for ex in items if needle in [c.lower() for c in (ex.library_categories or [])]]
    return items


def list_warmup_templates(
    db: Session,
    *,
    target_activity: str | None = None,
    active_only: bool = True,
) -> list[WarmupTemplate]:
    stmt = select(WarmupTemplate).order_by(WarmupTemplate.name)
    if active_only:
        stmt = stmt.where(WarmupTemplate.is_active.is_(True))
    if target_activity and target_activity.strip():
        stmt = stmt.where(WarmupTemplate.target_activity == target_activity.strip().lower())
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
    _validate_exercise_links(
        db,
        current_id=None,
        regression_id=data.regression_exercise_id,
        progression_id=data.progression_exercise_id,
    )
    exercise = Exercise(
        slug=slug,
        name=data.name.strip(),
        description=data.description.strip() if data.description else None,
        category=data.category,
        movement_pattern=data.movement_pattern,
        difficulty=data.difficulty,
        family_slug=_normalize_family_slug(data.family_slug),
        variant_label=data.variant_label.strip() if data.variant_label and data.variant_label.strip() else None,
        progression_level=data.progression_level,
        regression_exercise_id=data.regression_exercise_id,
        progression_exercise_id=data.progression_exercise_id,
        tracking_type=data.tracking_type,
        is_unilateral=data.is_unilateral,
        pain_threshold_max=data.pain_threshold_max,
        muscle_group=data.muscle_group.strip().lower() if data.muscle_group else None,
        body_region=data.body_region.strip().lower() if data.body_region else None,
        primary_muscles=[m.strip() for m in data.primary_muscles if m.strip()],
        secondary_muscles=[m.strip() for m in data.secondary_muscles if m.strip()],
        subgroups=[s.strip() for s in data.subgroups if s.strip()],
        emphasis_region=data.emphasis_region.strip() if data.emphasis_region else None,
        library_categories=[c.strip().lower() for c in data.library_categories if c.strip()],
        impact_level=(data.impact_level or "low").strip().lower(),
        rehabilitation=data.rehabilitation,
        rehabilitation_phase=data.rehabilitation_phase,
        rehabilitation_goals=[g.strip().lower() for g in data.rehabilitation_goals if g.strip()],
        injury_conditions=[i.strip().lower() for i in data.injury_conditions if i.strip()],
        requires_supervision=data.requires_supervision,
        sport_tags=[s.strip().lower() for s in data.sport_tags if s.strip()],
        ramp_phase=data.ramp_phase.strip().lower() if data.ramp_phase else None,
        difficulty_score=data.difficulty_score,
        home_friendly=data.home_friendly,
        requires_anchor=data.requires_anchor,
        requires_bench=data.requires_bench,
        is_technical_variant=data.is_technical_variant,
        tags=[t.strip().lower() for t in data.tags if t.strip()],
        equipment_ids=eq_ids,
        contraindicated_injury_ids=inj_ids,
        cues=data.cues.strip() if data.cues else None,
        safety_notes=data.safety_notes.strip() if data.safety_notes else None,
        common_mistakes=data.common_mistakes.strip() if data.common_mistakes else None,
        symptom_response=data.symptom_response.strip() if data.symptom_response else None,
        media_path=data.media_path,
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
    if "regression_exercise_id" in updates or "progression_exercise_id" in updates:
        _validate_exercise_links(
            db,
            current_id=exercise.id,
            regression_id=updates.get("regression_exercise_id", exercise.regression_exercise_id),
            progression_id=updates.get("progression_exercise_id", exercise.progression_exercise_id),
        )
    if "family_slug" in updates:
        updates["family_slug"] = _normalize_family_slug(updates["family_slug"])
    if "primary_muscles" in updates and updates["primary_muscles"] is not None:
        updates["primary_muscles"] = [
            m.strip() for m in updates["primary_muscles"] if m.strip()
        ]
    for text_field in (
        "name",
        "description",
        "variant_label",
        "cues",
        "safety_notes",
        "video_url",
        "body_region",
        "ramp_phase",
        "common_mistakes",
        "symptom_response",
    ):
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
            "intensity_preference": (
                p.intensity_preference.value if p.intensity_preference else "balanced"
            ),
            "training_why": p.training_why or "Sin motivación registrada",
            "strength_weekdays": ", ".join(p.strength_weekdays or []) or "sin definir",
            "running_weekdays": ", ".join(p.running_weekdays or []) or "sin definir",
            "weekday_focus_map": ", ".join(
                f"{day}: {focus}" for day, focus in (p.weekday_focus_map or {}).items()
            )
            or "Lo decide la IA",
            "weekly_custom_config": (
                str(p.weekly_custom_config)
                if getattr(p, "weekly_custom_config", None)
                else "Sin reglas personalizadas"
            ),
            "session_duration_policy": (
                f"Máximo {p.session_duration_minutes} min por disponibilidad"
                if p.session_duration_minutes
                else "Sin límite fijo (la IA define duración incremental)"
            ),
            "training_location": p.training_location.value if p.training_location else "mixed",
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


def list_ai_execution_logs(
    db: Session,
    *,
    limit: int = 40,
    agent_key: str | None = None,
) -> list[AiExecutionLogPublic]:
    stmt = select(AiExecutionLog, User.email).join(User, User.id == AiExecutionLog.user_id)
    if agent_key:
        stmt = stmt.where(AiExecutionLog.agent_key == agent_key)
    stmt = stmt.order_by(AiExecutionLog.created_at.desc()).limit(max(1, min(limit, 100)))
    rows = db.execute(stmt).all()
    results: list[AiExecutionLogPublic] = []
    for log, email in rows:
        item = AiExecutionLogPublic.model_validate(log)
        item.user_email = email
        results.append(item)
    return results


def generate_plan_for_user(db: Session, target_user_id: uuid.UUID) -> TrainingPlan:
    user = db.get(User, target_user_id)
    if user is None:
        raise ResourceNotFoundError("No encontramos al atleta solicitado.")
    return training_plan_service.generate_initial_plan(db, user, force_regenerate=True)


def get_user_current_plan(db: Session, target_user_id: uuid.UUID) -> TrainingPlan:
    user = db.get(User, target_user_id)
    if user is None:
        raise ResourceNotFoundError("No encontramos al atleta solicitado.")
    return training_plan_service.get_current_plan(db, user)
