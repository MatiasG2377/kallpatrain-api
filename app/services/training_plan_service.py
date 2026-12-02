import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.models.exercise import Exercise
from app.models.training_plan import (
    PlanStatus,
    SessionStatus,
    TrainingPlan,
    TrainingSession,
    TrainingSessionItem,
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


def _load_plan_with_sessions(db: Session, plan_id: uuid.UUID) -> TrainingPlan:
    stmt = (
        select(TrainingPlan)
        .where(TrainingPlan.id == plan_id)
        .options(
            selectinload(TrainingPlan.sessions)
            .selectinload(TrainingSession.items)
            .selectinload(TrainingSessionItem.exercise)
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
            .selectinload(TrainingSessionItem.exercise)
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

    db.add(session_row)
    db.commit()

    refreshed = db.scalar(
        select(TrainingSession)
        .where(TrainingSession.id == session_id)
        .options(
            selectinload(TrainingSession.items).selectinload(TrainingSessionItem.exercise)
        )
    )
    return refreshed or session_row
