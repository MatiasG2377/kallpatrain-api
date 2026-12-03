from decimal import Decimal
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session, selectinload

from app.models.exercise import Exercise
from app.models.training_plan import (
    NextIntensityPreference,
    PlanStatus,
    SessionBlockType,
    SessionStatus,
    TrainingPlan,
    TrainingSession,
    TrainingSessionItem,
    WorkoutSetLog,
)
from app.models.user import User
from app.schemas.profile import WEEKDAY_ORDER
from app.schemas.training_plan import SessionFeedbackCreate
from app.services import ai_orchestrator, muscle_progress_service

WEEKDAY_RANK = {day: idx for idx, day in enumerate(WEEKDAY_ORDER)}


class PlanNotFoundError(Exception):
    pass


class SessionNotFoundError(Exception):
    pass


class SessionItemNotFoundError(Exception):
    pass


class UnsafeExerciseError(Exception):
    pass


def _load_plan_with_sessions(db: Session, plan_id: uuid.UUID) -> TrainingPlan:
    stmt = (
        select(TrainingPlan)
        .where(TrainingPlan.id == plan_id)
        .options(
            selectinload(TrainingPlan.sessions)
            .selectinload(TrainingSession.items)
            .selectinload(TrainingSessionItem.exercise),
            selectinload(TrainingPlan.sessions)
            .selectinload(TrainingSession.items)
            .selectinload(TrainingSessionItem.set_logs),
        )
    )
    plan = db.scalar(stmt)
    if plan is None:
        raise PlanNotFoundError("No encontramos un plan activo todavía.")
    return plan


def get_current_plan(db: Session, user: User) -> TrainingPlan:
    """Obtiene el plan vigente del atleta con sus sesiones y ejercicios."""
    stmt = (
        select(TrainingPlan)
        .where(TrainingPlan.user_id == user.id, TrainingPlan.is_current.is_(True))
        .options(
            selectinload(TrainingPlan.sessions)
            .selectinload(TrainingSession.items)
            .selectinload(TrainingSessionItem.exercise),
            selectinload(TrainingPlan.sessions)
            .selectinload(TrainingSession.items)
            .selectinload(TrainingSessionItem.set_logs),
        )
        .order_by(TrainingPlan.version.desc())
    )
    plan = db.scalar(stmt)
    if plan is None:
        raise PlanNotFoundError("Todavía no tienes un plan generado.")
    return plan


def generate_initial_plan(
    db: Session,
    user: User,
    *,
    force_regenerate: bool = True,
) -> TrainingPlan:
    """Genera y persiste un plan estructurado inicial para el atleta autenticado."""
    if not force_regenerate:
        existing = db.scalar(
            select(TrainingPlan).where(
                TrainingPlan.user_id == user.id,
                TrainingPlan.is_current.is_(True),
            )
        )
        if existing is not None:
            return _load_plan_with_sessions(db, existing.id)

    result = ai_orchestrator.orchestrate_initial_plan(db, user)

    max_version = (
        db.scalar(
            select(func.max(TrainingPlan.version)).where(TrainingPlan.user_id == user.id)
        )
        or 0
    )

    db.execute(
        update(TrainingPlan)
        .where(TrainingPlan.user_id == user.id, TrainingPlan.is_current.is_(True))
        .values(is_current=False, status=PlanStatus.ARCHIVED)
    )

    plan = TrainingPlan(
        user_id=user.id,
        version=max_version + 1,
        status=result.plan_status,
        title=result.payload.title,
        coach_summary=result.payload.coach_summary,
        safety_banner=result.payload.safety_banner,
        macro_phases=[phase.model_dump() for phase in result.payload.macro_phases],
        weekly_focus=result.payload.weekly_focus,
        source_agent_key=result.agent_key,
        source_agent_version=result.agent_version,
        generation_mode=result.generation_mode,
        is_current=True,
    )
    db.add(plan)
    db.flush()

    exercises_by_slug = {
        ex.slug: ex for ex in db.scalars(select(Exercise).where(Exercise.is_active.is_(True))).all()
    }

    sorted_sessions = sorted(
        result.payload.sessions,
        key=lambda s: WEEKDAY_RANK.get(s.weekday, 99),
    )

    for day_idx, session_payload in enumerate(sorted_sessions):
        session_row = TrainingSession(
            plan_id=plan.id,
            week_number=1,
            weekday=session_payload.weekday,
            day_order=day_idx,
            session_type=session_payload.session_type,
            title=session_payload.title,
            objective=session_payload.objective,
            estimated_minutes=session_payload.estimated_minutes,
            target_rpe=session_payload.target_rpe,
            status=SessionStatus.PLANNED,
        )
        db.add(session_row)
        db.flush()

        for item_idx, item_payload in enumerate(session_payload.items):
            exercise = exercises_by_slug.get(item_payload.exercise_slug)
            db.add(
                TrainingSessionItem(
                    session_id=session_row.id,
                    exercise_id=exercise.id if exercise else None,
                    order_index=item_idx,
                    block_type=item_payload.block_type,
                    sets=item_payload.sets,
                    prescription=item_payload.prescription,
                    rest_seconds=item_payload.rest_seconds,
                    coach_note=item_payload.coach_note,
                    safety_guardrail=item_payload.safety_guardrail,
                )
            )

    db.commit()
    # Deja el plan alineado con el piso clínico vigente: cada sesión recibe su
    # decisión de readiness desde el primer momento (no solo tras un check-in).
    from app.services import readiness_service

    readiness_service.reevaluate_for_user(
        db,
        user,
        agent_key="clinical_safety_gate",
        trigger_action="on_generate_weekly_plan",
    )
    return _load_plan_with_sessions(db, plan.id)


def record_session_feedback(
    db: Session,
    user: User,
    session_id: uuid.UUID,
    data: SessionFeedbackCreate,
) -> TrainingSession:
    """Registra check-in de sesión (RPE, dolor 0-10, notas) para futura re-evaluación semanal."""
    stmt = (
        select(TrainingSession)
        .join(TrainingPlan, TrainingPlan.id == TrainingSession.plan_id)
        .where(
            TrainingSession.id == session_id,
            TrainingPlan.user_id == user.id,
        )
        .options(
            selectinload(TrainingSession.items).selectinload(TrainingSessionItem.exercise)
        )
    )
    session_row = db.scalar(stmt)
    if session_row is None:
        raise SessionNotFoundError("No encontramos la sesión solicitada en tu plan.")

    session_row.status = data.status
    session_row.athlete_rpe = data.athlete_rpe
    session_row.athlete_pain_level = data.athlete_pain_level
    session_row.athlete_next_intensity = data.athlete_next_intensity
    session_row.athlete_notes = (data.athlete_notes or "").strip() or None
    session_row.completed_at = (
        datetime.now(UTC) if data.status != SessionStatus.PLANNED else None
    )

    if data.status == SessionStatus.COMPLETED:
        muscle_progress_service.apply_session_progress(db, user, session_row)

    if data.set_logs:
        valid_item_ids = {item.id for item in session_row.items}
        target_item_ids = {
            log.session_item_id for log in data.set_logs if log.session_item_id in valid_item_ids
        }
        if target_item_ids:
            db.execute(
                delete(WorkoutSetLog).where(
                    WorkoutSetLog.session_item_id.in_(target_item_ids),
                    WorkoutSetLog.user_id == user.id,
                )
            )
            for log in data.set_logs:
                if log.session_item_id not in valid_item_ids:
                    continue
                db.add(
                    WorkoutSetLog(
                        session_item_id=log.session_item_id,
                        user_id=user.id,
                        set_number=log.set_number,
                        reps_completed=log.reps_completed,
                        weight_kg=(
                            Decimal(str(log.weight_kg)) if log.weight_kg is not None else None
                        ),
                        duration_seconds=log.duration_seconds,
                        notes=(log.notes or "").strip() or None,
                    )
                )

    db.add(session_row)
    db.commit()

    refreshed = db.scalar(
        select(TrainingSession)
        .where(TrainingSession.id == session_id)
        .options(
            selectinload(TrainingSession.items).selectinload(TrainingSessionItem.exercise),
            selectinload(TrainingSession.items).selectinload(TrainingSessionItem.set_logs),
        )
    )
    return refreshed or session_row


def advance_to_next_week(db: Session, user: User) -> TrainingPlan:
    """Genera la siguiente semana (Semana N+1) ajustando carga según el feedback previo y piso clínico."""
    current = get_current_plan(db, user)
    prev_week = max((s.week_number for s in current.sessions), default=1)
    next_week = prev_week + 1

    completed = [s for s in current.sessions if s.status == SessionStatus.COMPLETED]
    max_pain = max((s.athlete_pain_level or 0 for s in completed), default=0)
    increase_votes = sum(
        1 for s in completed if s.athlete_next_intensity == NextIntensityPreference.INCREASE
    )
    reduce_votes = sum(
        1 for s in completed if s.athlete_next_intensity == NextIntensityPreference.REDUCE
    )

    from app.services import profile_service, readiness_service
    from app.services.clinical_rules import build_safety_verdict

    summary = profile_service.get_onboarding_summary(db, user)
    safety = build_safety_verdict(summary)

    if max_pain >= 3 or reduce_votes > increase_votes:
        delta_sets = -1
        delta_rpe = -1
        prog_note = f"Semana {next_week}: descarga protectora según dolor/fatiga reportada."
    elif max_pain <= 1 and increase_votes > reduce_votes and len(completed) >= 1:
        delta_sets = 1
        delta_rpe = 1
        prog_note = f"Semana {next_week}: progresión de volumen/intensidad aplicada."
    else:
        delta_sets = 0
        delta_rpe = 0
        prog_note = f"Semana {next_week}: consolidación de carga y técnica."

    result = ai_orchestrator.orchestrate_initial_plan(db, user)

    max_version = (
        db.scalar(
            select(func.max(TrainingPlan.version)).where(TrainingPlan.user_id == user.id)
        )
        or 0
    )

    db.execute(
        update(TrainingPlan)
        .where(TrainingPlan.user_id == user.id, TrainingPlan.is_current.is_(True))
        .values(is_current=False, status=PlanStatus.ARCHIVED)
    )

    plan = TrainingPlan(
        user_id=user.id,
        version=max_version + 1,
        status=result.plan_status,
        title=f"Semana {next_week} · {result.payload.title}"[:160],
        coach_summary=f"{prog_note} {result.payload.coach_summary}"[:1000],
        safety_banner=result.payload.safety_banner,
        macro_phases=[phase.model_dump() for phase in result.payload.macro_phases],
        weekly_focus=result.payload.weekly_focus,
        source_agent_key="strength_progression",
        source_agent_version=result.agent_version,
        generation_mode=result.generation_mode,
        is_current=True,
    )
    db.add(plan)
    db.flush()

    exercises_by_slug = {
        ex.slug: ex for ex in db.scalars(select(Exercise).where(Exercise.is_active.is_(True))).all()
    }
    sorted_sessions = sorted(
        result.payload.sessions,
        key=lambda s: WEEKDAY_RANK.get(s.weekday, 99),
    )

    for day_idx, session_payload in enumerate(sorted_sessions):
        adjusted_rpe = max(4, min(session_payload.target_rpe + delta_rpe, safety.max_rpe))
        session_row = TrainingSession(
            plan_id=plan.id,
            week_number=next_week,
            weekday=session_payload.weekday,
            day_order=day_idx,
            session_type=session_payload.session_type,
            title=session_payload.title,
            objective=session_payload.objective,
            estimated_minutes=session_payload.estimated_minutes,
            target_rpe=adjusted_rpe,
            status=SessionStatus.PLANNED,
        )
        db.add(session_row)
        db.flush()

        for item_idx, item_payload in enumerate(session_payload.items):
            exercise = exercises_by_slug.get(item_payload.exercise_slug)
            adjusted_sets = item_payload.sets
            if item_payload.block_type == SessionBlockType.MAIN:
                adjusted_sets = max(2, min(item_payload.sets + delta_sets, 5))
            db.add(
                TrainingSessionItem(
                    session_id=session_row.id,
                    exercise_id=exercise.id if exercise else None,
                    order_index=item_idx,
                    block_type=item_payload.block_type,
                    sets=adjusted_sets,
                    prescription=item_payload.prescription,
                    rest_seconds=item_payload.rest_seconds,
                    coach_note=item_payload.coach_note,
                    safety_guardrail=item_payload.safety_guardrail,
                )
            )

    db.commit()
    readiness_service.reevaluate_for_user(
        db,
        user,
        agent_key="strength_progression",
        trigger_action="on_workout_complete",
    )
    return _load_plan_with_sessions(db, plan.id)


def _load_owned_item(
    db: Session,
    user: User,
    item_id: uuid.UUID,
) -> TrainingSessionItem:
    stmt = (
        select(TrainingSessionItem)
        .join(TrainingSession, TrainingSession.id == TrainingSessionItem.session_id)
        .join(TrainingPlan, TrainingPlan.id == TrainingSession.plan_id)
        .where(
            TrainingSessionItem.id == item_id,
            TrainingPlan.user_id == user.id,
        )
        .options(
            selectinload(TrainingSessionItem.exercise),
            selectinload(TrainingSessionItem.set_logs),
        )
    )
    item = db.scalar(stmt)
    if item is None:
        raise SessionItemNotFoundError("No encontramos ese ejercicio en tu plan.")
    return item


def get_item_alternatives(
    db: Session,
    user: User,
    item_id: uuid.UUID,
    *,
    limit: int = 8,
) -> list[Exercise]:
    """Devuelve alternativas seguras del catálogo compatibles con equipo, lesiones y patrón."""
    item = _load_owned_item(db, user, item_id)
    current = item.exercise

    from app.services import admin_service, profile_service
    from app.services.clinical_rules import build_safety_verdict

    summary = profile_service.get_onboarding_summary(db, user)
    safety = build_safety_verdict(summary)
    all_exercises = admin_service.list_exercises(db, active_only=True)
    safe_pool, _, _, _ = ai_orchestrator.filter_safe_exercises(
        db,
        summary=summary,
        all_exercises=all_exercises,
        verdict=safety,
    )

    def _score(ex: Exercise) -> tuple[int, int, str]:
        if current is None:
            return (2, ex.progression_level, ex.name)
        same_family = 0 if (ex.family_slug and ex.family_slug == current.family_slug) else 1
        same_muscle = 0 if (ex.muscle_group and ex.muscle_group == current.muscle_group) else 1
        same_pattern = 0 if ex.movement_pattern == current.movement_pattern else 1
        return (same_family * 4 + same_muscle * 2 + same_pattern, ex.progression_level, ex.name)

    candidates = [ex for ex in safe_pool if current is None or ex.id != current.id]
    candidates.sort(key=_score)
    return candidates[:limit]


def substitute_session_item(
    db: Session,
    user: User,
    item_id: uuid.UUID,
    exercise_id: uuid.UUID,
) -> TrainingSessionItem:
    """Reemplaza el ejercicio de un ítem del plan validando seguridad clínica."""
    item = _load_owned_item(db, user, item_id)
    target = db.scalar(
        select(Exercise).where(Exercise.id == exercise_id, Exercise.is_active.is_(True))
    )
    if target is None:
        raise UnsafeExerciseError("El ejercicio seleccionado no existe o está inactivo.")

    from app.services import profile_service
    from app.services.clinical_rules import build_safety_verdict, evaluate_exercise

    summary = profile_service.get_onboarding_summary(db, user)
    safety = build_safety_verdict(summary)
    allowed, reason = evaluate_exercise(target, safety)
    if not allowed:
        raise UnsafeExerciseError(reason or "Este ejercicio no es seguro para tu estado actual.")

    item.exercise_id = target.id
    db.add(item)
    db.commit()
    return _load_owned_item(db, user, item_id)
