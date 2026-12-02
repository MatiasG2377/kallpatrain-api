"""Motor determinista de readiness y veto de sesiones.

La decisión se calcula con reglas clínicas duras y auditables; la IA solo puede
endurecerla, nunca relajarla. Este módulo no depende del LLM para decidir.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.models.exercise import Exercise, ExerciseCategory
from app.models.limitation import UserLimitation
from app.models.readiness import (
    DECISION_SEVERITY,
    AthleteCheckin,
    CheckinSource,
    PlanDecision,
    ReadinessDecision,
)
from app.models.training_plan import (
    SessionBlockType,
    SessionStatus,
    SessionType,
    TrainingPlan,
    TrainingSession,
    TrainingSessionItem,
)
from app.models.user import User
from app.schemas.profile import WEEKDAY_ORDER
from app.schemas.readiness import AthleteCheckinCreate, SessionReadinessRequest
from app.schemas.training_plan import GeneratedSessionItemPayload, GeneratedSessionPayload
from app.services import clinical_rules

RUNNING_LIKE_TYPES = (SessionType.RUNNING, SessionType.HYBRID)
HOLD_DECISIONS = (
    ReadinessDecision.HOLD_RUNNING,
    ReadinessDecision.HOLD_ALL,
    ReadinessDecision.SEEK_MEDICAL,
)


class ReadinessError(Exception):
    pass


class CheckinNotFoundError(Exception):
    pass


class SessionNotInPlanError(Exception):
    pass


@dataclass(frozen=True)
class ReadinessAssessment:
    """Resultado estructurado del triaje de readiness."""

    decision: ReadinessDecision
    reason: str
    recheck_after_hours: int | None
    evidence: dict

    @property
    def blocks_all(self) -> bool:
        return self.decision in (ReadinessDecision.HOLD_ALL, ReadinessDecision.SEEK_MEDICAL)

    @property
    def blocks_running(self) -> bool:
        return self.decision == ReadinessDecision.HOLD_RUNNING or self.blocks_all


def _severity(value: object) -> int:
    if isinstance(value, ReadinessDecision):
        return DECISION_SEVERITY[value]
    return DECISION_SEVERITY[ReadinessDecision(str(value))]


def _recheck_hours(decision: ReadinessDecision) -> int | None:
    return {
        ReadinessDecision.SEEK_MEDICAL: 24,
        ReadinessDecision.HOLD_ALL: 12,
        ReadinessDecision.HOLD_RUNNING: 24,
        ReadinessDecision.GO_REDUCED: 12,
        ReadinessDecision.GO: None,
    }[decision]


def _pain_text(pain_now: int, pain_24h: int | None) -> str:
    if pain_24h is not None and pain_24h > pain_now:
        return f"dolor {pain_now}/10 ahora y {pain_24h}/10 en las últimas 24 h"
    return f"dolor {pain_now}/10"


def assess_readiness(
    *,
    pain_now: int,
    pain_24h: int | None = None,
    sleep_hours: float | None = None,
    fatigue: int | None = None,
    session_type: SessionType | None = None,
    safety: clinical_rules.SafetyVerdict | None = None,
    note: str | None = None,
) -> ReadinessAssessment:
    """Calcula la decisión de readiness con precedencia clínica explícita.

    Orden: SEEK_MEDICAL > HOLD_ALL > HOLD_RUNNING > GO_REDUCED > GO.
    """
    safety = safety or clinical_rules.SafetyVerdict()
    pain_now = max(0, min(10, int(pain_now or 0)))
    pain_24h = None if pain_24h is None else max(0, min(10, int(pain_24h)))
    running_like = session_type in RUNNING_LIKE_TYPES

    evidence = {
        "pain_now": pain_now,
        "pain_24h": pain_24h,
        "sleep_hours": sleep_hours,
        "fatigue": fatigue,
        "session_type": session_type.value if session_type else None,
        "treatment": None,
        "safety": {
            "impact_cap": safety.impact_cap,
            "run_clearance": safety.run_clearance,
            "max_rpe": safety.max_rpe,
            "medical_clearance_required": safety.medical_clearance_required,
            "active_injury_ids": sorted(safety.active_injury_ids),
        },
        "note": note,
    }

    def result(decision: ReadinessDecision, reason: str) -> ReadinessAssessment:
        evidence["treatment"] = _treatment_for(decision)
        return ReadinessAssessment(
            decision=decision,
            reason=reason,
            recheck_after_hours=_recheck_hours(decision),
            evidence=evidence,
        )

    # 1. Derivación médica: dolor alto o banderas de alarma.
    if pain_now >= 6 or (pain_24h or 0) >= 5:
        return result(
            ReadinessDecision.SEEK_MEDICAL,
            (
                f"{_pain_text(pain_now, pain_24h).capitalize()}. Hoy no entrenes: "
                "descansa y consulta a un profesional de salud antes de retomar. "
                "Si hay inflamación, imposibilidad de apoyar o dolor que despierta por la noche, busca atención médica."
            ),
        )

    # 2. Dolor alto: no hay entrenamiento seguro hoy.
    if pain_now >= 4:
        return result(
            ReadinessDecision.HOLD_ALL,
            (
                f"{_pain_text(pain_now, pain_24h).capitalize()}. Hoy toca recuperación: "
                "movilidad muy suave, respiración y descanso. Sin fuerza, sin impacto y sin carrera."
            ),
        )

    # 3. Dolor moderado: la carrera es lo primero que se retira.
    if pain_now >= 3:
        if running_like:
            return result(
                ReadinessDecision.HOLD_RUNNING,
                (
                    f"{_pain_text(pain_now, pain_24h).capitalize()}. Hoy no corras: "
                    "cambiamos la carrera por movilidad y fuerza protectora. "
                    "Puedes entrenar fuerza suave si el dolor no sube durante la sesión."
                ),
            )
        return result(
            ReadinessDecision.GO_REDUCED,
            (
                f"{_pain_text(pain_now, pain_24h).capitalize()}. Reduce la sesión: "
                f"RPE máximo {min(safety.max_rpe, 5)}/10, sin impacto y detente si el dolor sube de 3/10."
            ),
        )

    # 4. Dolor de las últimas 24 h.
    if (pain_24h or 0) >= 3:
        if running_like:
            return result(
                ReadinessDecision.HOLD_RUNNING,
                (
                    f"{_pain_text(pain_now, pain_24h).capitalize()} recientes. "
                    "Hoy no corras: prioriza movilidad y fuerza protectora hasta que el dolor baje de 3/10."
                ),
            )
        return result(
            ReadinessDecision.GO_REDUCED,
            (
                f"{_pain_text(pain_now, pain_24h).capitalize()} recientes. "
                f"Entrena suave, con RPE ≤ {min(safety.max_rpe, 6)}/10 y sin impacto."
            ),
        )

    # 5. Piso clínico agregado: si el veredicto no permite correr, la decisión
    #    global no puede ser GO aunque el dolor autoreportado sea bajo.
    if not safety.running_allowed:
        return result(
            ReadinessDecision.HOLD_RUNNING,
            (
                f"Tu molestia activa ({safety.run_hold_reason}) mantiene la carrera en pausa. "
                "Hoy toca movilidad y fuerza protectora; volvemos a correr cuando el dolor post-sesión "
                "y a las 24 h se mantenga ≤ 2/10."
            ),
        )

    # 5b. Autorización de trote suave: se puede correr, pero sin intervalos.
    if safety.easy_run_only and running_like:
        return result(
            ReadinessDecision.GO_REDUCED,
            (
                f"Por {safety.run_hold_reason} solo se permite trote muy suave Z2. "
                "Nada de intervalos, cuestas ni series; detente si el dolor sube de 2/10."
            ),
        )

    # 6. Recuperación incompleta.
    if sleep_hours is not None and sleep_hours < 5:
        return result(
            ReadinessDecision.GO_REDUCED,
            (
                f"Dormiste {sleep_hours:g} h. Baja la carga de hoy: "
                f"RPE ≤ {min(safety.max_rpe, 5)}/10, técnica limpia y sin buscar récords."
            ),
        )
    if fatigue is not None and fatigue >= 8:
        return result(
            ReadinessDecision.GO_REDUCED,
            (
                f"Fatiga {fatigue}/10. Hoy entrenamos suave: "
                f"RPE ≤ {min(safety.max_rpe, 5)}/10 y recortamos volumen si hace falta."
            ),
        )
    if safety.medical_clearance_required:
        return result(
            ReadinessDecision.GO_REDUCED,
            (
                "Tu cuestionario PAR-Q sigue activo. Mantén RPE ≤ 6/10 y no progreses cargas "
                "hasta tener autorización médica."
            ),
        )

    # 7. Molestia leve: se puede entrenar, con margen.
    if pain_now >= 1 or (pain_24h or 0) >= 2 or safety.max_rpe <= 7:
        return result(
            ReadinessDecision.GO_REDUCED,
            (
                "Hay una molestia leve registrada. Puedes entrenar, pero con margen: "
                f"RPE ≤ {min(safety.max_rpe, 7)}/10, sin impacto y con seguimiento del dolor."
            ),
        )

    return result(
        ReadinessDecision.GO,
        (
            "Sin banderas de riesgo hoy. Puedes seguir el plan siempre que el dolor "
            "se mantenga ≤ 2/10 durante y después de la sesión."
        ),
    )


def _treatment_for(decision: ReadinessDecision) -> str:
    return {
        ReadinessDecision.GO: "continue_plan",
        ReadinessDecision.GO_REDUCED: "reduce_load",
        ReadinessDecision.HOLD_RUNNING: "replace_running_with_protective_work",
        ReadinessDecision.HOLD_ALL: "recovery_only",
        ReadinessDecision.SEEK_MEDICAL: "stop_and_seek_medical",
    }[decision]


def current_safety_verdict(
    db: Session,
    user: User,
) -> tuple[object, clinical_rules.SafetyVerdict]:
    """Construye el piso clínico vigente a partir de las limitaciones activas."""
    from app.services import profile_service

    summary = profile_service.get_onboarding_summary(db, user)
    return summary, clinical_rules.build_safety_verdict(summary)


def _load_current_plan(db: Session, user: User) -> TrainingPlan | None:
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
    return db.scalar(stmt)


def _weekday_now() -> str:
    return WEEKDAY_ORDER[datetime.now(UTC).weekday()]


def _weekday_rank(day: str) -> int:
    try:
        return WEEKDAY_ORDER.index(day)
    except ValueError:
        return 99


def next_planned_session(plan: TrainingPlan | None) -> TrainingSession | None:
    if plan is None:
        return None
    planned = [s for s in plan.sessions if s.status == SessionStatus.PLANNED]
    if not planned:
        return None
    planned.sort(key=lambda s: s.day_order)
    today_rank = _weekday_rank(_weekday_now())
    for session in planned:
        if _weekday_rank(session.weekday) >= today_rank:
            return session
    return planned[0]


def _is_running_like(session: TrainingSession) -> bool:
    return session.session_type in RUNNING_LIKE_TYPES


def _deactivate_active_decisions(db: Session, user: User) -> uuid.UUID | None:
    previous = db.scalar(
        select(PlanDecision)
        .where(PlanDecision.user_id == user.id, PlanDecision.is_active.is_(True))
        .order_by(PlanDecision.created_at.desc())
    )
    db.execute(
        update(PlanDecision)
        .where(PlanDecision.user_id == user.id, PlanDecision.is_active.is_(True))
        .values(is_active=False)
    )
    return previous.id if previous else None


def _persist_decision(
    db: Session,
    user: User,
    plan: TrainingPlan | None,
    session: TrainingSession | None,
    assessment: ReadinessAssessment,
    *,
    agent_key: str,
    trigger_action: str,
    supersedes_id: uuid.UUID | None,
) -> PlanDecision:
    now = datetime.now(UTC)
    decision = PlanDecision(
        user_id=user.id,
        plan_id=plan.id if plan else None,
        session_id=session.id if session else None,
        decision=assessment.decision,
        reason=assessment.reason,
        evidence=assessment.evidence,
        agent_key=agent_key,
        agent_version=1,
        valid_until=(
            now + timedelta(hours=assessment.recheck_after_hours)
            if assessment.recheck_after_hours
            else None
        ),
        recheck_after_hours=assessment.recheck_after_hours,
        supersedes_id=supersedes_id,
        is_active=True,
    )
    db.add(decision)
    db.flush()
    return decision


def _target_sessions(
    plan: TrainingPlan | None,
    assessment: ReadinessAssessment,
    session_id: uuid.UUID | None,
) -> list[TrainingSession]:
    if plan is None:
        return []
    if session_id is not None:
        return [s for s in plan.sessions if s.id == session_id and s.status == SessionStatus.PLANNED]
    planned = [s for s in plan.sessions if s.status == SessionStatus.PLANNED]
    if not planned:
        return []
    nxt = next_planned_session(plan)
    if assessment.blocks_all:
        return planned
    if assessment.decision == ReadinessDecision.HOLD_RUNNING:
        running = [s for s in planned if _is_running_like(s)]
        if nxt is not None and nxt not in running:
            running.append(nxt)
        return running
    return [nxt] if nxt is not None else []


def apply_assessment_to_plan(
    db: Session,
    plan: TrainingPlan | None,
    assessment: ReadinessAssessment,
    *,
    session_id: uuid.UUID | None = None,
    safety: clinical_rules.SafetyVerdict | None = None,
) -> tuple[list[uuid.UUID], list[uuid.UUID]]:
    """Marca las sesiones afectadas sin destruir la prescripción original."""
    if plan is None:
        return [], []
    planned = [s for s in plan.sessions if s.status == SessionStatus.PLANNED]
    for session in planned:
        session.readiness_decision = None
        session.readiness_reason = None

    targets = _target_sessions(plan, assessment, session_id)
    for session in targets:
        session.readiness_decision = assessment.decision
        session.readiness_reason = assessment.reason

    # El piso clínico se aplica sesión por sesión: aunque la decisión global sea
    # GO_REDUCED (p. ej. hoy toca fuerza), ninguna sesión de running puede
    # quedar iniciable si el veredicto mantiene la carrera bloqueada.
    if safety is not None and not safety.running_allowed:
        hold_reason = (
            f"Carrera en pausa por {safety.run_hold_reason}: sustituye la carrera por "
            "movilidad y fuerza protectora hasta que el dolor se mantenga ≤ 2/10."
        )
        for session in planned:
            if not _is_running_like(session):
                continue
            current = session.readiness_decision
            if current is None or _severity(current) < _severity(ReadinessDecision.HOLD_RUNNING):
                session.readiness_decision = ReadinessDecision.HOLD_RUNNING
                session.readiness_reason = hold_reason

    db.add_all(planned)
    affected = [s.id for s in planned if s.readiness_decision is not None]
    blocked = [s.id for s in planned if s.readiness_blocked]
    return affected, blocked


def _protective_alternative(
    db: Session,
    session: TrainingSession,
    safety: clinical_rules.SafetyVerdict,
) -> GeneratedSessionPayload | None:
    """Construye una sesión suave de movilidad/fuerza protectora desde el catálogo."""
    exercises = list(
        db.scalars(select(Exercise).where(Exercise.is_active.is_(True))).all()
    )
    allowed = [ex for ex in exercises if clinical_rules.exercise_allowed(ex, safety)]
    if not allowed:
        return None

    def pick(predicate) -> Exercise | None:
        return next((ex for ex in allowed if predicate(ex)), None)

    chosen: list[tuple[Exercise, SessionBlockType, int, str]] = []
    seen: set[uuid.UUID] = set()

    def add(
        ex: Exercise | None,
        block: SessionBlockType,
        sets: int,
        prescription: str,
    ) -> None:
        if ex is None or ex.id in seen:
            return
        seen.add(ex.id)
        chosen.append((ex, block, sets, prescription))

    add(
        pick(
            lambda e: e.category == ExerciseCategory.RAMP
            and (e.impact_level or "low") == "low"
        ),
        SessionBlockType.RAMP,
        2,
        "5-8 min de movilidad articular suave y respiración",
    )
    add(
        pick(lambda e: e.category == ExerciseCategory.REHAB),
        SessionBlockType.REHAB,
        3,
        "3 x 8-10 reps lentas y controladas, sin dolor",
    )
    add(
        pick(lambda e: e.category == ExerciseCategory.CORE),
        SessionBlockType.CORE,
        3,
        "3 x 20-30 s de core estable, sin apneas",
    )
    add(
        pick(
            lambda e: e.category == ExerciseCategory.STRENGTH
            and (e.impact_level or "low") == "low"
            and not e.is_unilateral
        ),
        SessionBlockType.MAIN,
        3,
        "3 x 8-10 reps con peso corporal, RPE ≤ 5/10",
    )

    if not chosen:
        return None

    return GeneratedSessionPayload(
        weekday=session.weekday,
        session_type=SessionType.RECOVERY,
        title="Movilidad y fuerza protectora · carrera en pausa",
        objective=(
            "Sesión suave para mantener el hábito sin cargar la molestia: movilidad, "
            "core y fuerza protectora. Detente si el dolor sube de 2/10."
        ),
        estimated_minutes=25,
        target_rpe=min(4, safety.max_rpe),
        items=[
            GeneratedSessionItemPayload(
                exercise_slug=ex.slug,
                block_type=block,
                sets=sets,
                prescription=prescription,
                rest_seconds=45,
                coach_note=ex.cues,
                safety_guardrail=ex.safety_notes,
            )
            for ex, block, sets, prescription in chosen
        ],
    )


def _maybe_update_limitation_pain(
    db: Session,
    user: User,
    injury_tag_id: int | None,
    pain_now: int,
    pain_24h: int | None,
) -> None:
    """Refleja el dolor del check-in en la limitación activa de esa lesión."""
    if injury_tag_id is None:
        return
    limitation = db.scalar(
        select(UserLimitation)
        .where(
            UserLimitation.user_id == user.id,
            UserLimitation.injury_tag_id == injury_tag_id,
            UserLimitation.is_active.is_(True),
        )
        .order_by(UserLimitation.reported_at.desc())
    )
    if limitation is None:
        return
    limitation.current_pain_level = max(pain_now, pain_24h or 0)
    db.add(limitation)
    db.flush()


def record_checkin(
    db: Session,
    user: User,
    data: AthleteCheckinCreate,
) -> tuple[AthleteCheckin, PlanDecision | None, list[uuid.UUID], list[uuid.UUID]]:
    """Guarda el check-in, calcula la decisión y marca las sesiones afectadas."""
    plan = _load_current_plan(db, user)
    _maybe_update_limitation_pain(
        db,
        user,
        data.injury_tag_id,
        data.pain_now,
        data.pain_24h,
    )
    _, safety = current_safety_verdict(db, user)

    target_session: TrainingSession | None = None
    if data.session_id is not None and plan is not None:
        target_session = next(
            (s for s in plan.sessions if s.id == data.session_id),
            None,
        )
        if target_session is None:
            raise SessionNotInPlanError("La sesión indicada no pertenece a tu plan vigente.")
    elif plan is not None:
        target_session = next_planned_session(plan)

    session_type = (
        target_session.session_type
        if target_session is not None
        else (SessionType.RUNNING if plan is not None else SessionType.STRENGTH)
    )

    assessment = assess_readiness(
        pain_now=data.pain_now,
        pain_24h=data.pain_24h,
        sleep_hours=data.sleep_hours,
        fatigue=data.fatigue,
        session_type=session_type,
        safety=safety,
        note=data.note,
    )

    checkin = AthleteCheckin(
        user_id=user.id,
        plan_id=plan.id if plan else None,
        session_id=(target_session.id if target_session is not None else data.session_id),
        injury_tag_id=data.injury_tag_id,
        source=data.source,
        pain_now=data.pain_now,
        pain_24h=data.pain_24h,
        sleep_hours=data.sleep_hours,
        fatigue=data.fatigue,
        note=(data.note or "").strip() or None,
    )
    db.add(checkin)
    db.flush()

    supersedes_id = _deactivate_active_decisions(db, user)
    decision = _persist_decision(
        db,
        user,
        plan,
        target_session,
        assessment,
        agent_key="readiness_triage",
        trigger_action="on_pain_report",
        supersedes_id=supersedes_id,
    )
    affected, blocked = apply_assessment_to_plan(
        db,
        plan,
        assessment,
        session_id=data.session_id,
        safety=safety,
    )
    db.commit()
    db.refresh(checkin)
    db.refresh(decision)
    return checkin, decision, affected, blocked


def reevaluate_for_user(
    db: Session,
    user: User,
    *,
    agent_key: str = "clinical_safety_gate",
    trigger_action: str = "on_pain_report",
) -> PlanDecision | None:
    """Recalcula la decisión vigente sin un check-in nuevo.

    Se usa cuando cambia una limitación (dolor, severidad o estado), para que el
    plan deje de ofrecer sesiones que ya no son seguras.
    """
    plan = _load_current_plan(db, user)
    if plan is None:
        return None
    _, safety = current_safety_verdict(db, user)

    last_checkin = db.scalar(
        select(AthleteCheckin)
        .where(AthleteCheckin.user_id == user.id)
        .order_by(AthleteCheckin.recorded_at.desc())
    )
    next_session = next_planned_session(plan)
    session_type = (
        next_session.session_type if next_session is not None else SessionType.RUNNING
    )

    pain_now = last_checkin.pain_now if last_checkin else safety.max_pain
    pain_24h = last_checkin.pain_24h if last_checkin else None
    sleep_hours = last_checkin.sleep_hours if last_checkin else None
    fatigue = last_checkin.fatigue if last_checkin else None

    assessment = assess_readiness(
        pain_now=max(pain_now, safety.max_pain),
        pain_24h=pain_24h,
        sleep_hours=sleep_hours,
        fatigue=fatigue,
        session_type=session_type,
        safety=safety,
    )

    supersedes_id = _deactivate_active_decisions(db, user)
    decision = _persist_decision(
        db,
        user,
        plan,
        next_session,
        assessment,
        agent_key=agent_key,
        trigger_action=trigger_action,
        supersedes_id=supersedes_id,
    )
    apply_assessment_to_plan(db, plan, assessment, safety=safety)
    db.commit()
    db.refresh(decision)
    return decision


def evaluate_session(
    db: Session,
    user: User,
    session_id: uuid.UUID,
    data: SessionReadinessRequest | None = None,
) -> tuple[TrainingSession, ReadinessAssessment, GeneratedSessionPayload | None]:
    """Gate previo a una sesión concreta; opcionalmente registra un check-in."""
    plan = _load_current_plan(db, user)
    if plan is None:
        raise SessionNotInPlanError("Todavía no tienes un plan generado.")
    session = next((s for s in plan.sessions if s.id == session_id), None)
    if session is None:
        raise SessionNotInPlanError("No encontramos la sesión solicitada en tu plan.")

    last_checkin = db.scalar(
        select(AthleteCheckin)
        .where(AthleteCheckin.user_id == user.id)
        .order_by(AthleteCheckin.recorded_at.desc())
    )

    pain_now = data.pain_now if data and data.pain_now is not None else None
    if pain_now is None and last_checkin is not None:
        pain_now = last_checkin.pain_now
    pain_now = pain_now or 0
    pain_24h = data.pain_24h if data and data.pain_24h is not None else (
        last_checkin.pain_24h if last_checkin else None
    )
    sleep_hours = data.sleep_hours if data and data.sleep_hours is not None else (
        last_checkin.sleep_hours if last_checkin else None
    )
    fatigue = data.fatigue if data and data.fatigue is not None else (
        last_checkin.fatigue if last_checkin else None
    )

    if data is not None:
        _maybe_update_limitation_pain(db, user, data.injury_tag_id, pain_now, pain_24h)

    _, safety = current_safety_verdict(db, user)
    assessment = assess_readiness(
        pain_now=pain_now,
        pain_24h=pain_24h,
        sleep_hours=sleep_hours,
        fatigue=fatigue,
        session_type=session.session_type,
        safety=safety,
        note=data.note if data else None,
    )

    if data is not None:
        checkin = AthleteCheckin(
            user_id=user.id,
            plan_id=plan.id,
            session_id=session.id,
            injury_tag_id=data.injury_tag_id,
            source=CheckinSource.PRE_SESSION,
            pain_now=pain_now,
            pain_24h=pain_24h,
            sleep_hours=sleep_hours,
            fatigue=fatigue,
            note=(data.note or "").strip() or None,
        )
        db.add(checkin)

    supersedes_id = _deactivate_active_decisions(db, user)
    _persist_decision(
        db,
        user,
        plan,
        session,
        assessment,
        agent_key="readiness_triage",
        trigger_action="on_pain_report",
        supersedes_id=supersedes_id,
    )
    apply_assessment_to_plan(db, plan, assessment, session_id=session.id, safety=safety)
    db.commit()
    db.refresh(session)

    alternative = None
    if session.readiness_blocked:
        alternative = _protective_alternative(db, session, safety)
    return session, assessment, alternative


def get_today(db: Session, user: User) -> dict:
    """Vista de Hoy: último check-in, decisión activa y próxima sesión."""
    plan = _load_current_plan(db, user)
    checkin = db.scalar(
        select(AthleteCheckin)
        .where(AthleteCheckin.user_id == user.id)
        .order_by(AthleteCheckin.recorded_at.desc())
    )
    decision = db.scalar(
        select(PlanDecision)
        .where(PlanDecision.user_id == user.id, PlanDecision.is_active.is_(True))
        .order_by(PlanDecision.created_at.desc())
    )
    nxt = next_planned_session(plan)
    return {
        "checkin": checkin,
        "decision": decision,
        "next_session_id": nxt.id if nxt else None,
        "next_session_title": nxt.title if nxt else None,
        "next_session_weekday": nxt.weekday if nxt else None,
    }


def list_checkins(db: Session, user: User, limit: int = 30) -> list[AthleteCheckin]:
    return list(
        db.scalars(
            select(AthleteCheckin)
            .where(AthleteCheckin.user_id == user.id)
            .order_by(AthleteCheckin.recorded_at.desc())
            .limit(max(1, min(limit, 100)))
        ).all()
    )
