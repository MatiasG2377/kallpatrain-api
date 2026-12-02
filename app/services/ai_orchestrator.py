import json
import logging
import re
import time
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.ai_agent import AgentTriggerAction, AiAgent
from app.models.ai_execution_log import AiExecutionLog
from app.models.equipment import Equipment
from app.models.exercise import Exercise, ExerciseCategory, MovementPattern
from app.models.training_plan import (
    PlanStatus,
    SessionBlockType,
    SessionStatus,
    SessionType,
    TrainingPlan,
    TrainingSession,
)
from app.models.user import User
from app.models.user_profile import TrainingGoal
from app.schemas.evolution import AthleteEvolutionSummary
from app.schemas.profile import WEEKDAY_ORDER, OnboardingSummary
from app.schemas.training_plan import (
    GeneratedPlanPayload,
    GeneratedSessionItemPayload,
    GeneratedSessionPayload,
    MacroPhaseSchema,
)
from app.services import admin_service, evolution_service, profile_service
from app.services.clinical_rules import (
    EASY_RUN_SLUGS,
    SafetyVerdict,
    build_safety_verdict,
    exercise_allowed,
)

logger = logging.getLogger("kallpatrain.ai")

WEEKDAY_INDEX = {code: idx for idx, code in enumerate(WEEKDAY_ORDER)}
WEEKDAY_LABELS_ES = {
    "mon": "Lunes",
    "tue": "Martes",
    "wed": "Miércoles",
    "thu": "Jueves",
    "fri": "Viernes",
    "sat": "Sábado",
    "sun": "Domingo",
}


class AiGenerationError(Exception):
    """Error controlado cuando la generación de plan IA no puede completarse."""


class _SafeDict(dict):
    def __missing__(self, key: str) -> str:
        return f"{{{key}}}"


@dataclass
class AthleteAiContext:
    summary: OnboardingSummary
    evolution: AthleteEvolutionSummary
    safe_exercises: list[Exercise]
    all_exercises_by_id: dict[uuid.UUID, Exercise]
    all_exercises_by_slug: dict[str, Exercise]
    allowed_by_slug: dict[str, Exercise]
    safety: SafetyVerdict
    max_active_pain: int
    active_injury_ids: set[int]
    medical_clearance_required: bool
    pain_guardrail_active: bool
    recovery_return_mode: bool = False
    recovery_stage: str = "normal"
    recent_completed_sessions: int = 0
    recent_max_pain: int = 0
    recovery_guidance: str = ""


@dataclass
class OrchestratedPlanResult:
    payload: GeneratedPlanPayload
    plan_status: PlanStatus
    agent_key: str
    agent_version: int
    generation_mode: str
    execution_log: AiExecutionLog


def filter_safe_exercises(
    db: Session,
    *,
    summary: OnboardingSummary,
    all_exercises: list[Exercise],
    verdict: SafetyVerdict | None = None,
) -> tuple[list[Exercise], dict[uuid.UUID, Exercise], int, set[int]]:
    """Filtra determinísticamente ejercicios seguros según equipo, lesión y dolor.

    El veredicto clínico (``clinical_rules``) es el piso duro: una lesión activa
    restringe impacto y carrera aunque el dolor reportado sea 0/10.
    """
    by_id = {ex.id: ex for ex in all_exercises}
    active_limitations = [lim for lim in summary.limitations if lim.is_active]
    active_injury_ids = {lim.injury_tag_id for lim in active_limitations}
    max_active_pain = max((lim.current_pain_level for lim in active_limitations), default=0)
    safety = verdict or build_safety_verdict(summary)

    user_equipment_ids = {eq.id for eq in summary.equipment}
    bodyweight_id = db.scalar(select(Equipment.id).where(Equipment.slug == "bodyweight"))
    gps_watch_id = db.scalar(select(Equipment.id).where(Equipment.slug == "gps_watch"))

    base_available_ids = set(user_equipment_ids)
    if bodyweight_id is not None:
        base_available_ids.add(bodyweight_id)

    def _matches_equipment(ex: Exercise) -> bool:
        req_ids = set(ex.equipment_ids or [])
        if not req_ids:
            return True
        if req_ids & base_available_ids:
            return True
        # El reloj GPS es opcional para sesiones de carrera o caminata-carrera.
        if (
            ex.category == ExerciseCategory.RUNNING
            and gps_watch_id is not None
            and req_ids == {gps_watch_id}
        ):
            return True
        return False

    available = [ex for ex in all_exercises if _matches_equipment(ex)]
    safe = [ex for ex in available if exercise_allowed(ex, safety)]

    # Red de seguridad: si el dolor o los topes dejan el catálogo vacío, conservamos
    # únicamente opciones de bajo impacto y nunca reintroducimos contraindicados.
    if not safe:
        safe = [
            ex
            for ex in available
            if not ex.is_technical_variant
            and not (set(ex.contraindicated_injury_ids or []) & active_injury_ids)
            and (ex.impact_level or "low") == "low"
            and (
                ex.category in (ExerciseCategory.RAMP, ExerciseCategory.REHAB, ExerciseCategory.CORE)
                or ex.rehabilitation
            )
        ]
    if not safe:
        safe = [
            ex
            for ex in available
            if not ex.is_technical_variant
            and not (set(ex.contraindicated_injury_ids or []) & active_injury_ids)
            and (ex.impact_level or "low") != "high"
        ]

    return safe, by_id, max_active_pain, active_injury_ids


def build_athlete_ai_context(db: Session, user: User) -> AthleteAiContext:
    """Consolida perfil, evolución, equipo, lesiones y catálogo seguro del atleta."""
    summary = profile_service.get_onboarding_summary(db, user)
    evolution = evolution_service.get_athlete_evolution(db, user)
    all_exercises = admin_service.list_exercises(db, active_only=True)
    safety = build_safety_verdict(summary)
    safe_exercises, by_id, max_pain, active_injuries = filter_safe_exercises(
        db,
        summary=summary,
        all_exercises=all_exercises,
        verdict=safety,
    )
    allowed_by_slug = {ex.slug: ex for ex in safe_exercises}
    all_by_slug = {ex.slug: ex for ex in all_exercises}
    medical_required = bool(summary.profile.medical_clearance_required)
    pain_guardrail = medical_required or max_pain >= 3 or safety.run_clearance == "blocked"

    recent_sessions = list(
        db.scalars(
            select(TrainingSession)
            .join(TrainingPlan, TrainingPlan.id == TrainingSession.plan_id)
            .where(
                TrainingPlan.user_id == user.id,
                TrainingSession.status == SessionStatus.COMPLETED,
            )
            .order_by(TrainingSession.completed_at.desc())
            .limit(10)
        ).all()
    )
    recent_completed_count = len(recent_sessions)
    recent_pains = [
        s.athlete_pain_level for s in recent_sessions if s.athlete_pain_level is not None
    ]
    recent_max_pain = max(recent_pains, default=0)
    latest_next_pref = (
        recent_sessions[0].athlete_next_intensity.value
        if recent_sessions and recent_sessions[0].athlete_next_intensity is not None
        else None
    )

    custom_cfg = _to_plain_dict(getattr(summary.profile, "weekly_custom_config", None))
    combined_notes = " ".join(
        [
            summary.profile.notes_for_ai or "",
            str(custom_cfg.get("custom_rules_note") or ""),
            " ".join(s.athlete_notes or "" for s in recent_sessions[:3]),
        ]
    ).lower()
    recovery_keywords = (
        "recuper",
        "lesion",
        "lesión",
        "volver a correr",
        "retorno",
        "molestia",
        "dolor",
    )
    is_rehab_goal = summary.profile.primary_goal == TrainingGoal.REHAB_RETURN
    recovery_return_mode = (
        is_rehab_goal
        or pain_guardrail
        or max_pain > 0
        or recent_max_pain > 0
        or bool(active_injuries)
        or any(kw in combined_notes for kw in recovery_keywords)
    )

    if not recovery_return_mode:
        recovery_stage = "normal"
        recovery_guidance = "Atleta sin protocolo de retorno activo; progresión estándar."
    elif (
        medical_required
        or max_pain >= 3
        or recent_max_pain >= 3
        or latest_next_pref == "reduce"
        or (is_rehab_goal and recent_completed_count == 0)
    ):
        recovery_stage = "caco_intro"
        recovery_guidance = (
            "ETAPA 1 RETORNO (CACO inicial): Prohibido prescribir 10 km, tiradas largas o intervalos. "
            "Iniciar paso a paso con bloques cortos CACO (10-15 min, p. ej. 5x 1 min trote suave / 2 min caminata) "
            "y trabajo protector de baja carga hasta sostener dolor <= 2/10."
        )
    elif max_pain > 0 or recent_max_pain >= 2 or recent_completed_count < 4:
        recovery_stage = "1km_2km_return"
        recovery_guidance = (
            f"ETAPA 2 RETORNO ({recent_completed_count} sesiones registradas, dolor reciente máx {max(max_pain, recent_max_pain)}/10): "
            "Avanzar paso a paso de CACO a 1-2 km suaves en Zona 2 (15-22 min). Prohibido saltar a 5-10 km o intervalos; "
            "subir volumen solo si dolor post-sesión y a las 24 h se mantiene <= 2/10."
        )
    else:
        recovery_stage = "3km_5km_progression"
        recovery_guidance = (
            f"ETAPA 3 RETORNO ({recent_completed_count} sesiones completadas con dolor controlado): "
            "Permitido progresar gradualmente a 3-5 km suaves Z2 manteniendo regla de no subir >15% semanal "
            "y retroceder a CACO si reaparece dolor > 2/10."
        )

    return AthleteAiContext(
        summary=summary,
        evolution=evolution,
        safe_exercises=safe_exercises,
        all_exercises_by_id=by_id,
        all_exercises_by_slug=all_by_slug,
        allowed_by_slug=allowed_by_slug,
        safety=safety,
        max_active_pain=max_pain,
        active_injury_ids=active_injuries,
        medical_clearance_required=medical_required,
        pain_guardrail_active=pain_guardrail,
        recovery_return_mode=recovery_return_mode,
        recovery_stage=recovery_stage,
        recent_completed_sessions=recent_completed_count,
        recent_max_pain=recent_max_pain,
        recovery_guidance=recovery_guidance,
    )


def _resolve_plan_agent(db: Session) -> AiAgent | None:
    agent = db.scalar(
        select(AiAgent).where(
            AiAgent.key == "onboarding_plan_architect",
            AiAgent.is_active.is_(True),
        )
    )
    if agent is not None:
        return agent
    return db.scalar(
        select(AiAgent).where(
            AiAgent.trigger_action == AgentTriggerAction.ON_ONBOARDING_COMPLETE,
            AiAgent.is_active.is_(True),
        )
    )


def _to_plain_dict(value: object) -> dict:
    if value is None:
        return {}
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")  # type: ignore[no-any-return]
    return dict(value) if isinstance(value, dict) else {}


def _format_weekly_custom_config(raw_val: object) -> str:
    raw_cfg = _to_plain_dict(raw_val)
    if not raw_cfg:
        return "Sin configuración personalizada avanzada (la IA decide libremente)"
    parts: list[str] = []
    addons = raw_cfg.get("daily_addons") or []
    if addons:
        parts.append(f"Refuerzos diarios activos: {', '.join(addons)}")
    note = (raw_cfg.get("custom_rules_note") or "").strip()
    if note:
        parts.append(f"Regla libre escrita por el atleta: «{note}»")
    days = raw_cfg.get("days") or {}
    if days:
        day_summaries: list[str] = []
        for day_code in WEEKDAY_ORDER:
            cfg = days.get(day_code)
            if not isinstance(cfg, dict):
                continue
            run_t = cfg.get("run_type", "auto")
            groups = cfg.get("muscle_groups") or []
            day_note = (cfg.get("notes") or "").strip()
            bits: list[str] = []
            if groups:
                bits.append(f"fuerza=[{', '.join(groups)}]")
            if run_t and run_t != "auto":
                bits.append(f"running={run_t}")
            if day_note:
                bits.append(f"nota=«{day_note}»")
            if bits:
                day_summaries.append(
                    f"{WEEKDAY_LABELS_ES.get(day_code, day_code)} ({'; '.join(bits)})"
                )
        if day_summaries:
            parts.append("Días personalizados: " + " | ".join(day_summaries))
    return " ; ".join(parts) or "Sin configuración personalizada avanzada (la IA decide libremente)"


def _render_prompts(agent: AiAgent | None, user: User, ctx: AthleteAiContext) -> tuple[str, str, dict]:
    p = ctx.summary.profile
    active_lims = [lim for lim in ctx.summary.limitations if lim.is_active]
    races_text = (
        ", ".join(
            f"{r.event_name or r.distance.value} ({r.distance.value}, prioridad {r.priority.value})"
            for r in ctx.summary.race_events
        )
        or "Sin carreras registradas"
    )
    metrics_text = (
        ", ".join(f"{m.metric_type.value}: {m.value} {m.unit}" for m in ctx.summary.metrics[:6])
        or "Sin métricas iniciales"
    )
    # Muestreo equilibrado: cupo por grupo muscular y, dentro de cada grupo,
    # una variante por familia antes de repetir. Así familias pequeñas (p. ej.
    # salto de cuerda) entran siempre al prompt aunque el grupo tenga muchas
    # variantes de pecho o running.
    grouped: dict[str, list[Exercise]] = {}
    for ex in ctx.safe_exercises:
        grp = ex.muscle_group or ex.category.value
        grouped.setdefault(grp, []).append(ex)

    GROUP_CAP = 6
    selected_prompt_ex: list[Exercise] = []
    group_counts: dict[str, int] = {}
    selected_ids: set[uuid.UUID] = set()
    for grp, group_ex in grouped.items():
        by_family: dict[str, list[Exercise]] = {}
        for ex in group_ex:
            by_family.setdefault(ex.family_slug or ex.slug, []).append(ex)
        level = 0
        while group_counts.get(grp, 0) < GROUP_CAP:
            added = False
            for family_ex in by_family.values():
                if group_counts.get(grp, 0) >= GROUP_CAP:
                    break
                if level < len(family_ex):
                    candidate = family_ex[level]
                    selected_prompt_ex.append(candidate)
                    selected_ids.add(candidate.id)
                    group_counts[grp] = group_counts.get(grp, 0) + 1
                    added = True
            if not added:
                break
            level += 1

    # Si sobran cupos (grupos pequeños), se rellena hasta 48 con variedad.
    if len(selected_prompt_ex) < 48:
        for ex in ctx.safe_exercises:
            if len(selected_prompt_ex) >= 48:
                break
            grp = ex.muscle_group or ex.category.value
            if ex.id in selected_ids or group_counts.get(grp, 0) >= 8:
                continue
            selected_prompt_ex.append(ex)
            selected_ids.add(ex.id)
            group_counts[grp] = group_counts.get(grp, 0) + 1

    catalog_for_prompt = [
        {
            "slug": ex.slug,
            "name": ex.name,
            "category": ex.category.value,
            "muscle_group": ex.muscle_group,
            "library_categories": ex.library_categories,
            "impact_level": ex.impact_level,
            "rehabilitation": ex.rehabilitation,
            "rehabilitation_phase": ex.rehabilitation_phase,
            "primary_muscles": ex.primary_muscles,
            "secondary_muscles": ex.secondary_muscles,
            "emphasis_region": ex.emphasis_region,
            "family_slug": ex.family_slug,
            "progression_level": ex.progression_level,
            "pain_threshold_max": ex.pain_threshold_max,
            "tracking_type": ex.tracking_type.value,
        }
        for ex in selected_prompt_ex
    ]

    intensity_pref = (
        p.intensity_preference.value if getattr(p, "intensity_preference", None) else "balanced"
    )
    focus_map = getattr(p, "weekday_focus_map", None) or {}
    focus_text = (
        ", ".join(f"{WEEKDAY_LABELS_ES.get(d, d)}: {f}" for d, f in focus_map.items())
        or "Sin foco fijo por día (la IA distribuye tren inferior, superior, core y running)"
    )
    custom_cfg_raw = getattr(p, "weekly_custom_config", None) or {}
    custom_cfg_text = _format_weekly_custom_config(custom_cfg_raw)
    duration_policy = (
        f"Tope máximo por disponibilidad: {p.session_duration_minutes} min (no excederlo)"
        if p.session_duration_minutes
        else "Sin límite rígido de duración: define los minutos incrementalmente según el objetivo (ej. rodajes cortos 25-35 min hoy escalando hacia tiradas largas 60-120 min en fases avanzadas)"
    )

    variables = _SafeDict(
        {
            "athlete_name": user.full_name or user.email,
            "primary_goal": p.primary_goal.value if p.primary_goal else "general_fitness",
            "coaching_tone": p.coaching_tone.value if p.coaching_tone else "motivational",
            "intensity_preference": intensity_pref,
            "training_why": p.training_why or "Sin motivación registrada",
            "strength_weekdays": ", ".join(p.strength_weekdays or []) or "sin definir",
            "running_weekdays": ", ".join(p.running_weekdays or []) or "sin definir",
            "weekday_focus_map": focus_text,
            "weekly_custom_config": custom_cfg_text,
            "session_duration_policy": duration_policy,
            "session_duration_minutes": (
                str(p.session_duration_minutes) if p.session_duration_minutes else "flexible"
            ),
            "training_location": p.training_location.value if p.training_location else "mixed",
            "medical_clearance": (
                "REQUIERE AUTORIZACIÓN MÉDICA" if ctx.medical_clearance_required else "Sin alertas PAR-Q"
            ),
            "active_limitations": ", ".join(
                f"{lim.injury_tag.name} ({lim.severity.value if hasattr(lim.severity, 'value') else lim.severity}, dolor {lim.current_pain_level}/10)"
                for lim in active_lims
            )
            or "Ninguna",
            "impact_cap": ctx.safety.impact_cap,
            "run_clearance": ctx.safety.run_clearance,
            "run_hold_reason": ctx.safety.run_hold_reason,
            "clinical_constraints": ctx.safety.summary_es(),
            "rpe_ceiling": str(ctx.safety.max_rpe),
            "available_equipment": ", ".join(eq.name for eq in ctx.summary.equipment)
            or "Peso corporal",
            "exercises_catalog_count": str(len(ctx.safe_exercises)),
            "exercises_sample": ", ".join(ex.slug for ex in ctx.safe_exercises[:12]) or "sin catálogo",
            "notes_for_ai": p.notes_for_ai or "Sin notas adicionales",
        }
    )

    default_system = (
        "Eres el entrenador principal de KallpaTrain. Tu tono es {coaching_tone} y el nivel de exigencia "
        "pedido por el atleta es {intensity_preference}. Responde SIEMPRE en español natural y progresivo. "
        "Usa ÚNICAMENTE los exercise_slug proporcionados en el catálogo seguro."
    )
    default_user = (
        "Atleta: {athlete_name}\n"
        "Objetivo: {primary_goal} | Exigencia solicitada: {intensity_preference} | Motivación: {training_why}\n"
        "Agenda fuerza: {strength_weekdays} | Running: {running_weekdays}\n"
        "Personalización por día: {weekday_focus_map}\n"
        "Reglas avanzadas y splits: {weekly_custom_config}\n"
        "Política de duración: {session_duration_policy} | Lugar: {training_location}\n"
        "Seguridad PAR-Q: {medical_clearance}\n"
        "Molestias activas: {active_limitations}\n"
        "Equipo disponible: {available_equipment}\n"
        "Carreras objetivo: " + races_text + "\n"
        "Métricas base: " + metrics_text + "\n"
        "Notas para IA: {notes_for_ai}\n"
    )

    system_tpl = agent.system_prompt if agent else default_system
    user_tpl = agent.prompt_template if agent else default_user

    rendered_system = (
        system_tpl.format_map(variables)
        + "\n\nREGLAS ESTRICTAS DE SALIDA JSON:\n"
        "- Devuelve solo JSON válido conforme al esquema solicitado.\n"
        "- Cada ejercicio debe usar exclusivamente uno de los exercise_slug permitidos.\n"
        "- Si hay alerta PAR-Q o dolor activo >= 3/10, mantén target_rpe <= 6 e incluye safety_banner.\n"
        "- RETORNO PROGRESIVO: Si el atleta está en recuperación/lesión, NUNCA prescribas 10 km ni ritmos altos de golpe; empieza paso a paso (CACO -> 1 km -> 2 km -> 3 km) según tolerancia de dolor.\n"
        "- AUTONOMÍA SEGURA: puedes prescribir MENOS sesiones, menos volumen o RPE más bajo de lo que pide el atleta cuando la seguridad lo justifique; nunca más que el veredicto clínico.\n"
        "- Si run_clearance=blocked, PROHIBIDO incluir cualquier ejercicio de categoría running: propone movilidad, rehab o fuerza protectora y explica la pausa en safety_banner.\n"
        "- Si run_clearance=easy_only, solo se permite rodaje fácil Z2 o caminata-carrera; sin intervalos, cuestas ni series."
    )
    rendered_user = (
        user_tpl.format_map(variables)
        + f"\n\nSeguimiento de retorno / recuperación: {ctx.recovery_guidance}\n"
        + f"Veredicto clínico determinista (no negociable): {ctx.safety.summary_es()}\n"
        + f"Carreras objetivo: {races_text}\nMétricas base: {metrics_text}\n"
        + f"Catálogo seguro permitido (USA SOLO ESTOS exercise_slug):\n{json.dumps(catalog_for_prompt, ensure_ascii=False)}"
    )
    return rendered_system, rendered_user, dict(variables)


def _substitute_or_validate_exercise(
    slug: str,
    ctx: AthleteAiContext,
) -> Exercise | None:
    if slug in ctx.allowed_by_slug:
        return ctx.allowed_by_slug[slug]

    # Si pidió una variante bloqueada de la misma familia, intenta bajar por regression_exercise_id.
    candidate = ctx.all_exercises_by_slug.get(slug)
    visited: set[uuid.UUID] = set()
    while candidate is not None and candidate.id not in visited:
        visited.add(candidate.id)
        if candidate.slug in ctx.allowed_by_slug:
            return ctx.allowed_by_slug[candidate.slug]
        if candidate.regression_exercise_id is None:
            break
        candidate = ctx.all_exercises_by_id.get(candidate.regression_exercise_id)
    return None


def _pick_default_exercise_for_type(
    session_type: SessionType,
    ctx: AthleteAiContext,
) -> Exercise | None:
    preferred_categories = {
        SessionType.RUNNING: (ExerciseCategory.RUNNING, ExerciseCategory.RAMP),
        SessionType.REHAB: (ExerciseCategory.REHAB, ExerciseCategory.RAMP, ExerciseCategory.CORE),
        SessionType.RECOVERY: (ExerciseCategory.RAMP, ExerciseCategory.REHAB, ExerciseCategory.CORE),
        SessionType.STRENGTH: (ExerciseCategory.STRENGTH, ExerciseCategory.CORE, ExerciseCategory.REHAB),
        SessionType.HYBRID: (ExerciseCategory.STRENGTH, ExerciseCategory.RUNNING, ExerciseCategory.REHAB),
    }.get(session_type, (ExerciseCategory.STRENGTH, ExerciseCategory.REHAB))

    for category in preferred_categories:
        for ex in ctx.safe_exercises:
            if ex.category == category:
                return ex
    return ctx.safe_exercises[0] if ctx.safe_exercises else None


def _run_hold_substitute(ctx: AthleteAiContext) -> Exercise | None:
    """Alternativa sin carrera para cuando el veredicto clínico bloquea correr."""
    for category in (ExerciseCategory.RAMP, ExerciseCategory.REHAB, ExerciseCategory.CORE):
        for ex in ctx.safe_exercises:
            if ex.category == category and (ex.impact_level or "low") == "low":
                return ex
    return ctx.safe_exercises[0] if ctx.safe_exercises else None


def _easy_run_substitute(ctx: AthleteAiContext) -> Exercise | None:
    for slug in EASY_RUN_SLUGS:
        ex = ctx.allowed_by_slug.get(slug)
        if ex is not None:
            return ex
    return None


def _enforce_guardrails(
    payload: GeneratedPlanPayload,
    ctx: AthleteAiContext,
) -> tuple[GeneratedPlanPayload, PlanStatus]:
    """Valida ejercicios y aplica el veredicto clínico determinista (piso duro)."""
    max_rpe = ctx.safety.max_rpe
    plan_status = PlanStatus.ACTIVE

    # El banner clínico se compone aquí y no se delega al modelo: el LLM puede
    # redactar contexto, pero el aviso de seguridad debe existir siempre.
    banner_parts: list[str] = []
    if ctx.medical_clearance_required:
        plan_status = PlanStatus.NEEDS_CLEARANCE
        banner_parts.append(
            "Aviso PAR-Q activo: mantén la intensidad en RPE ≤ 6/10 y obtén autorización médica antes de progresar cargas o ritmos."
        )
    if ctx.safety.run_clearance == "blocked":
        banner_parts.append(
            f"Carrera en pausa por {ctx.safety.run_hold_reason}: priorizamos movilidad y fuerza protectora hasta que el dolor post-sesión y a las 24 h se mantenga ≤ 2/10."
        )
    elif ctx.safety.easy_run_only:
        banner_parts.append(
            f"Carrera limitada a trote suave Z2 por {ctx.safety.run_hold_reason}: sin intervalos, cuestas ni series hasta que el dolor ceda."
        )
    elif not ctx.safety.running_allowed:
        banner_parts.append(
            f"Carrera en pausa por {ctx.safety.run_hold_reason}: el tope de impacto actual no permite correr; priorizamos movilidad y fuerza protectora."
        )
    if ctx.max_active_pain >= 3:
        banner_parts.append(
            f"Control de dolor activo ({ctx.max_active_pain}/10): sesiones limitadas a RPE ≤ 6/10 y progresiones conservadoras."
        )
    if ctx.recovery_return_mode and ctx.safety.running_allowed:
        banner_parts.append(
            "Protocolo de retorno gradual activo: avanza paso a paso (CACO → 1-2 km Z2) solo si el dolor post-sesión y a las 24 h se mantiene ≤ 2/10."
        )

    safety_banner = " ".join(banner_parts) or payload.safety_banner

    restricted_return_slugs = {
        "intervalos-ritmo-run",
        "progressive-strides",
        "pogo-jumps-jump-rope",
        "squat-broad-jumps",
        "single-leg-landing-hops",
    }
    long_km_re = re.compile(r"\b(?:[4-9]|[1-9]\d+)\s*km\b", re.IGNORECASE)

    cleaned_sessions: list[GeneratedSessionPayload] = []
    for session in sorted(payload.sessions, key=lambda s: WEEKDAY_INDEX.get(s.weekday, 99)):
        valid_items: list[GeneratedSessionItemPayload] = []
        for item in session.items:
            resolved = _substitute_or_validate_exercise(item.exercise_slug, ctx)
            requested = ctx.all_exercises_by_slug.get(item.exercise_slug)
            prescription = item.prescription
            guardrail_note = item.safety_guardrail

            if resolved is None and requested is not None:
                replacement: Exercise | None = None
                if requested.category == ExerciseCategory.RUNNING:
                    if ctx.safety.run_clearance == "easy_only":
                        replacement = _easy_run_substitute(ctx)
                        if replacement is not None:
                            prescription = "20 min trote muy suave Z2 (sin intervalos ni cuestas)"
                            guardrail_note = "Carrera limitada a trote suave por molestia activa."
                    else:
                        replacement = _run_hold_substitute(ctx)
                        if replacement is not None:
                            prescription = "Movilidad + fuerza protectora (carrera en pausa)"
                            guardrail_note = (
                                f"Carrera en pausa por {ctx.safety.run_hold_reason}; no forzamos impacto."
                            )
                resolved = replacement

            if resolved is None:
                continue

            if (
                resolved.category == ExerciseCategory.RUNNING
                and not ctx.safety.allows_run_slug(resolved.slug)
            ):
                replacement = (
                    _easy_run_substitute(ctx)
                    if ctx.safety.run_clearance == "easy_only"
                    else _run_hold_substitute(ctx)
                )
                if replacement is not None:
                    resolved = replacement
                    prescription = "Movilidad + trabajo protector (carrera en pausa)"
                    guardrail_note = (
                        f"Carrera en pausa por {ctx.safety.run_hold_reason}; sustituida por trabajo protector."
                    )

            guardrail_note = guardrail_note or resolved.safety_notes

            if ctx.recovery_return_mode and ctx.recovery_stage in (
                "caco_intro",
                "1km_2km_return",
            ):
                if resolved.slug in restricted_return_slugs:
                    caco_ex = ctx.allowed_by_slug.get("progresion-correr-caminar")
                    easy_ex = ctx.allowed_by_slug.get("rodaje-facil-z2")
                    resolved = caco_ex or easy_ex or resolved
                    prescription = (
                        "15 min CACO inicial (5x 1 min trote suave / 2 min caminata)"
                        if ctx.recovery_stage == "caco_intro"
                        else "1-2 km muy suaves Z2 o 18 min CACO controlado"
                    )
                    guardrail_note = (
                        "Retorno gradual: velocidad/impacto sustituidos por progresión CACO/1-2 km hasta validar tolerancia sin dolor."
                    )
                elif resolved.category == ExerciseCategory.RUNNING and long_km_re.search(
                    prescription or ""
                ):
                    if ctx.recovery_stage == "caco_intro":
                        caco_ex = ctx.allowed_by_slug.get("progresion-correr-caminar")
                        if caco_ex is not None:
                            resolved = caco_ex
                        prescription = "15 min CACO inicial (5x 1 min trote / 2 min caminata)"
                    else:
                        prescription = "1-2 km trote continuo muy suave Z2 (retorno gradual)"
                    guardrail_note = (
                        "Distancia ajustada automáticamente por protocolo de recuperación paso a paso (sin saltos a 5-10 km)."
                    )

            valid_items.append(
                GeneratedSessionItemPayload(
                    exercise_slug=resolved.slug,
                    block_type=item.block_type,
                    sets=item.sets,
                    prescription=prescription,
                    rest_seconds=item.rest_seconds,
                    coach_note=item.coach_note or resolved.cues,
                    safety_guardrail=guardrail_note,
                )
            )

        if not valid_items:
            fallback_ex = _pick_default_exercise_for_type(session.session_type, ctx)
            if fallback_ex is not None:
                valid_items.append(
                    GeneratedSessionItemPayload(
                        exercise_slug=fallback_ex.slug,
                        block_type=(
                            SessionBlockType.REHAB
                            if fallback_ex.category == ExerciseCategory.REHAB
                            else SessionBlockType.MAIN
                        ),
                        sets=3,
                        prescription=(
                            "20 min ritmo suave Z2"
                            if fallback_ex.category == ExerciseCategory.RUNNING
                            else (
                                "Movilidad y trabajo protector (carrera en pausa)"
                                if ctx.safety.run_clearance == "blocked"
                                else "3 x 10-12 reps controladas"
                            )
                        ),
                        rest_seconds=60,
                        coach_note=fallback_ex.cues,
                        safety_guardrail=fallback_ex.safety_notes,
                    )
                )

        def _is_running_item(slug: str) -> bool:
            exercise = ctx.all_exercises_by_slug.get(slug)
            return exercise is not None and exercise.category == ExerciseCategory.RUNNING

        has_running_item = any(_is_running_item(i.exercise_slug) for i in valid_items)
        effective_type = session.session_type
        title = session.title
        if session.session_type == SessionType.RUNNING and not has_running_item:
            effective_type = SessionType.RECOVERY
            title = f"{session.title} · carrera en pausa"[:140]

        cleaned_sessions.append(
            GeneratedSessionPayload(
                weekday=session.weekday,
                session_type=effective_type,
                title=title,
                objective=session.objective,
                estimated_minutes=session.estimated_minutes,
                target_rpe=min(session.target_rpe, max_rpe),
                items=valid_items,
            )
        )

    sanitized = GeneratedPlanPayload(
        title=payload.title,
        coach_summary=payload.coach_summary,
        safety_banner=safety_banner,
        macro_phases=payload.macro_phases[:4],
        weekly_focus=payload.weekly_focus,
        sessions=cleaned_sessions,
    )
    return sanitized, plan_status


def _build_deterministic_fallback_plan(
    user: User,
    ctx: AthleteAiContext,
) -> GeneratedPlanPayload:
    """Genera un plan estructurado realista y seguro cuando no hay API key o falla Gemini."""
    p = ctx.summary.profile
    athlete_name = (user.full_name or user.email.split("@")[0]).strip()
    goal_label = {
        "hybrid_performance": "Rendimiento Híbrido (Fuerza + Running)",
        "race_prep": "Preparación de Carrera",
        "rehab_return": "Readaptación Segura y Retorno Progresivo",
        "muscle_gain": "Fuerza e Hipertrofia Funcional",
        "fat_loss": "Composición Corporal y Base Aeróbica",
        "general_fitness": "Salud y Condición Híbrida",
    }.get(p.primary_goal.value if p.primary_goal else "general_fitness", "Entrenamiento Híbrido")

    strength_days = list(p.strength_weekdays or [])
    running_days = list(p.running_weekdays or [])
    focus_map = dict(getattr(p, "weekday_focus_map", None) or {})
    custom_cfg = _to_plain_dict(getattr(p, "weekly_custom_config", None))
    custom_days = dict(custom_cfg.get("days") or {})
    daily_addons = set(custom_cfg.get("daily_addons") or [])
    custom_note_raw = (custom_cfg.get("custom_rules_note") or "").strip()
    custom_note_lower = custom_note_raw.lower()

    # Interpreta reglas libres comunes como "todos los días ... pierna/glúteo/rodilla" o "core diario"
    daily_keyword = any(
        kw in custom_note_lower
        for kw in ("todos los días", "todos los dias", "cada día", "cada dia", "diario", "diariamente")
    )
    if daily_keyword and any(
        kw in custom_note_lower for kw in ("pierna", "glúteo", "gluteo", "rodilla", "cadera")
    ):
        daily_addons.add("legs_rehab")
    if daily_keyword and "core" in custom_note_lower:
        daily_addons.add("core")

    for day, focus in focus_map.items():
        if focus in ("lower_body", "upper_body", "full_body", "core_rehab", "hybrid") and day not in strength_days:
            strength_days.append(day)
        if focus in ("run_easy", "run_long", "hybrid") and day not in running_days:
            running_days.append(day)

    for day, d_cfg in custom_days.items():
        if not isinstance(d_cfg, dict):
            continue
        if d_cfg.get("muscle_groups") and day not in strength_days:
            strength_days.append(day)
        if d_cfg.get("run_type") not in (None, "auto", "none") and day not in running_days:
            running_days.append(day)

    if not strength_days and not running_days:
        strength_days = ["mon", "wed", "fri"]
        running_days = ["tue", "sat"]

    intensity_pref = (
        p.intensity_preference.value if getattr(p, "intensity_preference", None) else "balanced"
    )
    base_sets = 4 if intensity_pref == "challenging" and not ctx.pain_guardrail_active else 3
    if intensity_pref == "conservative":
        target_rpe_strength = 5 if ctx.pain_guardrail_active else 6
        target_rpe_run = 5
    elif intensity_pref == "challenging":
        target_rpe_strength = 6 if ctx.pain_guardrail_active else 8
        target_rpe_run = 6 if ctx.pain_guardrail_active else 7
    else:
        target_rpe_strength = 6 if ctx.pain_guardrail_active else 7
        target_rpe_run = 5 if ctx.pain_guardrail_active else 6

    max_cap = int(p.session_duration_minutes) if p.session_duration_minutes else None

    def _bounded_minutes(ideal: int) -> int:
        return min(ideal, max_cap) if max_cap is not None else ideal

    ramp_ex = next((e for e in ctx.safe_exercises if e.category == ExerciseCategory.RAMP), None)
    rehab_ex = [e for e in ctx.safe_exercises if e.category == ExerciseCategory.REHAB]
    strength_ex = [e for e in ctx.safe_exercises if e.category == ExerciseCategory.STRENGTH]
    lower_ex = [
        e
        for e in strength_ex + rehab_ex
        if e.movement_pattern
        in (MovementPattern.SQUAT, MovementPattern.HINGE, MovementPattern.UNILATERAL)
    ]
    chest_ex = [
        e
        for e in strength_ex
        if e.movement_pattern == MovementPattern.PUSH or "pectoral" in (e.primary_muscles or [])
    ]
    arms_ex = [
        e
        for e in strength_ex
        if any(
            k in m.lower()
            for m in (e.primary_muscles or [])
            for k in ("bíceps", "tríceps", "braquial", "braquiorradial")
        )
        or "brazos" in e.slug
    ]
    back_ex = [
        e
        for e in strength_ex
        if e.movement_pattern == MovementPattern.PULL and e not in arms_ex
    ]
    upper_ex = [
        e
        for e in strength_ex
        if e.movement_pattern in (MovementPattern.PUSH, MovementPattern.PULL)
    ]
    core_ex = [e for e in ctx.safe_exercises if e.category == ExerciseCategory.CORE]
    run_ex = [e for e in ctx.safe_exercises if e.category == ExerciseCategory.RUNNING]
    stretch_ex = [
        e
        for e in ctx.safe_exercises
        if "flexibility" in (e.library_categories or [])
        or "cooldown" in (e.library_categories or [])
    ]
    active_injuries = {
        lim.injury_tag.slug for lim in ctx.summary.limitations if lim.is_active
    }
    injury_stretches = [
        e for e in stretch_ex if set(e.injury_conditions or []) & active_injuries
    ]
    caco_ex = next((e for e in run_ex if "correr-caminar" in e.slug), None)
    intervals_ex = next((e for e in run_ex if "intervalos" in e.slug), None)
    easy_run_ex = next((e for e in run_ex if "rodaje-facil" in e.slug), None)
    jump_rope_ex = [e for e in ctx.safe_exercises if (e.family_slug or "") == "jump-rope"]
    jump_rope_cap = 2 if intensity_pref == "challenging" else 1
    jump_rope_sessions = 0

    all_days = [d for d in WEEKDAY_ORDER if d in set(strength_days) | set(running_days)]
    sessions: list[GeneratedSessionPayload] = []

    focus_title_suffix = {
        "lower_body": "Piernas y Cadera",
        "upper_body": "Brazos y Torso",
        "full_body": "Cuerpo Completo",
        "core_rehab": "Core y Estabilidad",
        "run_easy": "Running Base Z2",
        "run_long": "Tirada Larga Incremental",
        "hybrid": "Bloque Híbrido",
    }
    muscle_group_labels = {
        "legs": "Piernas",
        "glutes": "Glúteo",
        "arms": "Brazos",
        "chest": "Pecho",
        "back": "Espalda",
        "shoulders": "Hombros",
        "core": "Core",
        "rehab": "Rehab",
        "full_body": "Full Body",
    }
    run_type_labels = {
        "caco": "CACO",
        "easy_run": "Easy Run Z2",
        "intervals": "Intervalos",
        "tempo": "Tempo",
        "long_run": "Tirada Larga",
    }

    for idx, day in enumerate(all_days):
        day_focus = focus_map.get(day, "auto")
        d_cfg = custom_days.get(day) if isinstance(custom_days.get(day), dict) else {}
        custom_groups = list(d_cfg.get("muscle_groups") or [])
        custom_run = d_cfg.get("run_type", "auto")

        is_strength = (
            day in strength_days
            or bool(custom_groups)
            or day_focus in ("lower_body", "upper_body", "full_body", "core_rehab", "hybrid")
        )
        is_run = (
            (day in running_days and custom_run != "none")
            or custom_run not in ("auto", "none")
            or (custom_run == "auto" and day_focus in ("run_easy", "run_long", "hybrid"))
        )

        # El veredicto clínico manda: si la carrera está en pausa, el día se
        # convierte en fuerza/rehabilitación protectora en lugar de eliminar la sesión.
        run_blocked_day = bool(is_run and not ctx.safety.running_allowed)
        if run_blocked_day:
            is_run = False
            is_strength = True

        items: list[GeneratedSessionItemPayload] = []
        added_slugs: set[str] = set()

        def _append_item(
            ex: Exercise | None,
            block_type: SessionBlockType,
            sets: int,
            prescription: str,
            rest_seconds: int,
            coach_note_override: str | None = None,
        ) -> None:
            if ex is None or ex.slug in added_slugs:
                return
            added_slugs.add(ex.slug)
            items.append(
                GeneratedSessionItemPayload(
                    exercise_slug=ex.slug,
                    block_type=block_type,
                    sets=sets,
                    prescription=prescription,
                    rest_seconds=rest_seconds,
                    coach_note=coach_note_override or ex.cues,
                    safety_guardrail=ex.safety_notes,
                )
            )

        if ramp_ex is not None or "mobility" in daily_addons:
            _append_item(ramp_ex, SessionBlockType.RAMP, 2, "8-10 reps por lado", 30)

        if is_strength:
            if custom_groups:
                for grp in custom_groups:
                    if grp in ("legs", "glutes"):
                        for ex in (lower_ex or rehab_ex)[:2]:
                            _append_item(ex, SessionBlockType.MAIN, base_sets, "8-12 reps controladas", 60)
                    elif grp == "arms":
                        for ex in (arms_ex or upper_ex)[:1]:
                            _append_item(ex, SessionBlockType.ACCESSORY, base_sets, "10-12 reps controladas", 60)
                    elif grp in ("chest", "shoulders"):
                        for ex in (chest_ex or upper_ex)[:1]:
                            _append_item(ex, SessionBlockType.MAIN, base_sets, "8-10 reps controladas", 75)
                    elif grp == "back":
                        for ex in (back_ex or upper_ex)[:1]:
                            _append_item(ex, SessionBlockType.MAIN, base_sets, "10 reps por lado", 60)
                    elif grp == "core" and core_ex:
                        _append_item(core_ex[0], SessionBlockType.CORE, base_sets, "30-40 s isométricos", 45)
                    elif grp == "rehab" and rehab_ex:
                        _append_item(rehab_ex[idx % len(rehab_ex)], SessionBlockType.REHAB, base_sets, "12 reps controladas", 45)
                    elif grp == "full_body":
                        for ex in strength_ex[:2]:
                            _append_item(ex, SessionBlockType.MAIN, base_sets, "8-10 reps controladas", 75)
            else:
                if day_focus == "lower_body":
                    pool = lower_ex or strength_ex
                elif day_focus == "upper_body":
                    pool = upper_ex or strength_ex
                elif day_focus == "core_rehab":
                    pool = rehab_ex + core_ex or strength_ex
                else:
                    pool = strength_ex

                if day_focus != "core_rehab":
                    for ex in pool[:2]:
                        _append_item(ex, SessionBlockType.MAIN, base_sets, "8-10 reps controladas", 75)
                if rehab_ex and day_focus != "upper_body":
                    picked_rehab = rehab_ex[idx % len(rehab_ex)]
                    _append_item(
                        picked_rehab,
                        SessionBlockType.REHAB,
                        base_sets,
                        "12 reps por lado" if picked_rehab.is_unilateral else "12 reps",
                        45,
                    )
                if core_ex and day_focus != "lower_body":
                    _append_item(core_ex[0], SessionBlockType.CORE, base_sets, "30-40 s isométricos", 45)

        # Micro-dosis diarias configuradas por el atleta (ej. pierna/glúteo todos los días por lesión)
        if "legs_rehab" in daily_addons:
            daily_leg_pool = rehab_ex or lower_ex
            if daily_leg_pool:
                chosen_daily = daily_leg_pool[idx % len(daily_leg_pool)]
                _append_item(
                    chosen_daily,
                    SessionBlockType.REHAB,
                    2,
                    "10-12 reps controladas (micro-dosis diaria)",
                    40,
                    coach_note_override=f"Refuerzo diario pierna/glúteo: {chosen_daily.cues or 'controlado y sin dolor'}",
                )
        if "core" in daily_addons and core_ex:
            _append_item(core_ex[0], SessionBlockType.CORE, 2, "30 s (refuerzo diario)", 30)

        effective_run_type = custom_run if custom_run not in ("auto", "none") else (
            "long_run" if day_focus == "run_long" else "easy_run"
        )
        if ctx.recovery_return_mode and ctx.recovery_stage == "caco_intro" and custom_run == "auto":
            effective_run_type = "caco"
        if is_run and ctx.safety.easy_run_only:
            effective_run_type = "easy_run"
        run_minutes = _bounded_minutes(
            18
            if ctx.recovery_return_mode and ctx.recovery_stage == "caco_intro"
            else (
                22
                if ctx.recovery_return_mode and ctx.recovery_stage == "1km_2km_return"
                else (
                    50
                    if effective_run_type == "long_run"
                    else (32 if effective_run_type == "intervals" else 35)
                )
            )
        )
        if is_run:
            if ctx.recovery_return_mode and ctx.recovery_stage == "caco_intro":
                picked_run = caco_ex or easy_run_ex or (run_ex[0] if run_ex else None)
            elif ctx.recovery_return_mode and ctx.recovery_stage == "1km_2km_return":
                picked_run = (
                    caco_ex
                    if effective_run_type in ("caco", "intervals")
                    else (easy_run_ex or caco_ex or (run_ex[0] if run_ex else None))
                )
            elif ctx.pain_guardrail_active or effective_run_type == "caco":
                picked_run = caco_ex or (run_ex[0] if run_ex else None)
            elif effective_run_type == "intervals":
                picked_run = intervals_ex or easy_run_ex or (run_ex[0] if run_ex else None)
            else:
                picked_run = easy_run_ex or (run_ex[idx % len(run_ex)] if run_ex else None)

            if picked_run is not None:
                if ctx.recovery_return_mode and ctx.recovery_stage == "caco_intro":
                    rx = f"{run_minutes} min CACO inicial (5x 1 min trote suave / 2 min caminata)"
                elif ctx.recovery_return_mode and ctx.recovery_stage == "1km_2km_return":
                    rx = (
                        f"{run_minutes} min CACO progresivo (trote/caminata)"
                        if picked_run.slug == "progresion-correr-caminar"
                        else f"1-2 km ({run_minutes} min) trote muy suave Z2 · retorno gradual"
                    )
                else:
                    rx = (
                        f"{run_minutes} min CACO progresivo (trote/caminata)"
                        if effective_run_type == "caco" or ctx.pain_guardrail_active
                        else (
                            f"{run_minutes} min con bloques rápidos controlados"
                            if effective_run_type == "intervals"
                            else (
                                f"{run_minutes} min Zona 2 progresiva (base para escalar km)"
                                if effective_run_type == "long_run"
                                else f"{run_minutes} min Zona 2 conversacional"
                            )
                        )
                    )
                _append_item(picked_run, SessionBlockType.CARDIO, 1, rx, 0)
            elif rehab_ex:
                _append_item(rehab_ex[0], SessionBlockType.REHAB, 3, "12 reps controladas", 45)

        # Conditioning con cuerda como bloque corto en días de fuerza, solo si
        # el atleta tiene el equipo y el veredicto clínico permite ese impacto.
        if (
            jump_rope_ex
            and jump_rope_sessions < jump_rope_cap
            and is_strength
            and not is_run
            and not ctx.pain_guardrail_active
            and ctx.safety.running_allowed
            and intensity_pref != "conservative"
        ):
            jr_index = min(idx, len(jump_rope_ex) - 1)
            jr_ex = jump_rope_ex[jr_index]
            _append_item(
                jr_ex,
                SessionBlockType.CARDIO,
                3,
                "3 x 40-60 s continuos con 30 s de descanso",
                30,
                coach_note_override=jr_ex.cues,
            )
            jump_rope_sessions += 1

        if injury_stretches:
            cooldown_ex = injury_stretches[idx % len(injury_stretches)]
        else:
            is_upper_day = day_focus == "upper_body" or (
                custom_groups and set(custom_groups) <= {"chest", "back", "arms", "shoulders"}
            )
            regional_stretches = [
                e
                for e in stretch_ex
                if (
                    (
                        is_upper_day
                        and (e.muscle_group or "") in ("pecho", "espalda", "hombros", "brazos")
                        and not any(
                            k in m.lower()
                            for m in (e.primary_muscles or [])
                            for k in ("isquio", "cuádriceps", "cuadriceps", "glúteo", "gluteo", "pantorrilla", "sóleo", "soleo")
                        )
                    )
                    or (not is_upper_day and (e.muscle_group or "") in ("piernas", "gluteos", "espalda"))
                )
            ]
            pool_stretch = regional_stretches or stretch_ex
            cooldown_ex = pool_stretch[idx % len(pool_stretch)] if pool_stretch else None
        cooldown_block = SessionBlockType.REHAB if injury_stretches else SessionBlockType.ACCESSORY
        _append_item(cooldown_ex, cooldown_block, 2, "30 s suave por lado", 15)

        if run_blocked_day:
            base_label = (
                " + ".join(muscle_group_labels.get(g, g) for g in custom_groups)
                if custom_groups
                else "Fuerza Protectora"
            )
            s_title = f"{WEEKDAY_LABELS_ES[day]} · {base_label} (carrera en pausa)"
        elif custom_groups or custom_run not in ("auto", "none"):
            title_parts: list[str] = [
                muscle_group_labels.get(g, g) for g in custom_groups
            ]
            if is_run and effective_run_type in run_type_labels:
                title_parts.append(run_type_labels[effective_run_type])
            s_title = f"{WEEKDAY_LABELS_ES[day]} · {' + '.join(title_parts) or 'Sesión Personalizada'}"
        elif day_focus in focus_title_suffix:
            s_title = f"{WEEKDAY_LABELS_ES[day]} · {focus_title_suffix[day_focus]}"
        elif is_strength and is_run:
            s_title = f"{WEEKDAY_LABELS_ES[day]} · Bloque Híbrido"
        elif is_strength:
            s_title = f"{WEEKDAY_LABELS_ES[day]} · Fuerza y Estabilidad"
        else:
            s_title = f"{WEEKDAY_LABELS_ES[day]} · Base Aeróbica Z2"

        if day_focus == "core_rehab":
            s_type = SessionType.REHAB
            s_obj = "Estabilidad de core, control pélvico y refuerzo protector sin fatiga sistémica."
            rpe = min(target_rpe_strength, 6)
            est_mins = _bounded_minutes(35)
        elif is_strength and is_run:
            s_type = SessionType.HYBRID
            s_obj = "Estímulo combinado respetando tus grupos musculares, carrera elegida y refuerzos diarios."
            rpe = target_rpe_strength
            est_mins = _bounded_minutes(60)
        elif is_strength:
            s_type = (
                SessionType.REHAB
                if ctx.pain_guardrail_active and not strength_ex
                else SessionType.STRENGTH
            )
            s_obj = (
                "Sesión protectora sin carrera: movilidad, estabilidad y fuerza de bajo impacto mientras la molestia cede."
                if run_blocked_day
                else "Construir fuerza específica según tus grupos musculares y progresión incremental."
            )
            rpe = target_rpe_strength
            est_mins = _bounded_minutes(50 if intensity_pref == "challenging" else 45)
        else:
            s_type = (
                SessionType.REHAB if ctx.pain_guardrail_active and not run_ex else SessionType.RUNNING
            )
            s_obj = (
                "Tirada aeróbica inicial para construir resistencia; la distancia crecerá semana a semana."
                if effective_run_type == "long_run"
                else "Desarrollar capacidad aeróbica o velocidad respetando el estímulo seleccionado."
            )
            rpe = target_rpe_run
            est_mins = run_minutes

        sessions.append(
            GeneratedSessionPayload(
                weekday=day,  # type: ignore[arg-type]
                session_type=s_type,
                title=s_title,
                objective=s_obj,
                estimated_minutes=est_mins,
                target_rpe=rpe,
                items=items,
            )
        )

    notes_snippet = f" Integrando tu nota: «{p.notes_for_ai}»." if p.notes_for_ai else ""
    custom_note_snippet = (
        f" Aplicando tu regla semanal: «{custom_note_raw}»." if custom_note_raw else ""
    )
    active_lims = [lim.injury_tag.name for lim in ctx.summary.limitations if lim.is_active]
    lim_snippet = (
        f" Hemos filtrado ejercicios incompatibles con {', '.join(active_lims)}."
        if active_lims
        else ""
    )
    dur_desc = (
        f"tope máx. {max_cap} min"
        if max_cap is not None
        else "duración adaptativa definida por la IA"
    )
    exig_label = {
        "conservative": "Conservador",
        "balanced": "Equilibrado",
        "challenging": "Exigente",
    }.get(intensity_pref, "Equilibrado")

    return GeneratedPlanPayload(
        title=f"Plan Inicial · {goal_label}",
        coach_summary=(
            f"Hola {athlete_name}, estructuramos tu primera semana hacia {goal_label} con exigencia "
            f"{exig_label} ({len(all_days)} sesiones/semana, {dur_desc}) y progresión incremental."
            f"{lim_snippet}{custom_note_snippet}{notes_snippet}"
        ),
        safety_banner=None,
        macro_phases=(
            [
                MacroPhaseSchema(
                    phase_number=1,
                    name="Fase 1 · Retorno Sin Dolor y CACO",
                    weeks="Semanas 1-2",
                    focus="Estabilidad articular, ejercicios de rehabilitación y bloques CACO (1 min trote / 2 min caminata) sin dolor > 2/10.",
                ),
                MacroPhaseSchema(
                    phase_number=2,
                    name="Fase 2 · Trote Continuo 1 a 3 km",
                    weeks="Semanas 3-5",
                    focus="Transición progresiva a 1-3 km continuos muy suaves en Z2 validando respuesta a las 24 h.",
                ),
                MacroPhaseSchema(
                    phase_number=3,
                    name="Fase 3 · Consolidación Gradual 5 km+",
                    weeks="Semanas 6-8",
                    focus="Incremento controlado de distancia (<15% semanal) y retorno seguro a ritmos según feedback.",
                ),
            ]
            if ctx.recovery_return_mode
            else [
                MacroPhaseSchema(
                    phase_number=1,
                    name="Fase 1 · Base Anatómica y Técnica",
                    weeks="Semanas 1-3",
                    focus="Control motor, estabilidad de cadera/core y adaptación gradual de tendones en Z2.",
                ),
                MacroPhaseSchema(
                    phase_number=2,
                    name="Fase 2 · Construcción Progresiva",
                    weeks="Semanas 4-7",
                    focus="Incremento controlado de volumen semanal y progresiones de fuerza unilateral.",
                ),
                MacroPhaseSchema(
                    phase_number=3,
                    name="Fase 3 · Consolidación y Objetivo",
                    weeks="Semanas 8-10",
                    focus="Afinación de ritmos específicos y chequeo semanal según RPE y dolor 0-10.",
                ),
            ]
        ),
        weekly_focus=(
            "Semana 1 enfocada en adherencia técnica, control de esfuerzo (RPE) y registro post-sesión "
            "para que la IA ajuste la Semana 2."
        ),
        sessions=sessions,
    )


def _call_gemini_structured(
    agent: AiAgent | None,
    rendered_system: str,
    rendered_user: str,
) -> tuple[GeneratedPlanPayload, int | None, int | None]:
    from google import genai
    from google.genai import types

    settings = get_settings()
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY no configurada")

    client = genai.Client(api_key=settings.gemini_api_key)
    model_name = agent.model_name if agent else "gemini-2.5-flash"
    temperature = float(agent.temperature) if agent else 0.25
    max_tokens = int(agent.max_tokens) if agent else 3000

    response = client.models.generate_content(
        model=model_name,
        contents=rendered_user,
        config=types.GenerateContentConfig(
            system_instruction=rendered_system,
            temperature=temperature,
            max_output_tokens=max_tokens,
            response_mime_type="application/json",
            response_schema=GeneratedPlanPayload,
        ),
    )

    usage = getattr(response, "usage_metadata", None)
    input_tokens = getattr(usage, "prompt_token_count", None) if usage else None
    output_tokens = getattr(usage, "candidates_token_count", None) if usage else None

    if getattr(response, "parsed", None) is not None and isinstance(
        response.parsed, GeneratedPlanPayload
    ):
        return response.parsed, input_tokens, output_tokens

    raw_text = getattr(response, "text", None)
    if not raw_text:
        raise RuntimeError("Gemini devolvió una respuesta vacía.")
    return GeneratedPlanPayload.model_validate_json(raw_text), input_tokens, output_tokens


def orchestrate_initial_plan(db: Session, user: User) -> OrchestratedPlanResult:
    """Orquesta contexto + prompt del agente + Gemini/fallback + guardrails + auditoría."""
    settings = get_settings()
    ctx = build_athlete_ai_context(db, user)
    agent = _resolve_plan_agent(db)
    agent_key = agent.key if agent else "onboarding_plan_architect"
    agent_version = agent.version if agent else 1
    model_name = agent.model_name if agent else "gemini-2.5-flash"
    trigger_action = (
        agent.trigger_action.value
        if agent
        else AgentTriggerAction.ON_ONBOARDING_COMPLETE.value
    )

    rendered_system, rendered_user, variables = _render_prompts(agent, user, ctx)
    prompt_snapshot = {
        "system_prompt": rendered_system,
        "user_prompt": rendered_user,
        "variables": variables,
        "allowed_exercise_slugs": [ex.slug for ex in ctx.safe_exercises],
        "pain_guardrail_active": ctx.pain_guardrail_active,
        "medical_clearance_required": ctx.medical_clearance_required,
    }

    started = time.perf_counter()
    raw_payload: GeneratedPlanPayload | None = None
    provider = "gemini"
    log_status = "success"
    error_message: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None

    if settings.gemini_api_key:
        try:
            raw_payload, input_tokens, output_tokens = _call_gemini_structured(
                agent,
                rendered_system,
                rendered_user,
            )
        except Exception as exc:
            error_message = str(exc)
            logger.warning("Gemini fallback activado para user=%s: %s", user.id, exc)
    else:
        error_message = "GEMINI_API_KEY no configurada; usando planificador determinístico."

    if raw_payload is None:
        if not settings.ai_enable_fallback:
            latency_ms = int((time.perf_counter() - started) * 1000)
            failed_log = AiExecutionLog(
                user_id=user.id,
                agent_id=agent.id if agent else None,
                agent_key=agent_key,
                agent_version=agent_version,
                trigger_action=trigger_action,
                model_name=model_name,
                provider="gemini",
                status="error",
                latency_ms=latency_ms,
                prompt_snapshot=prompt_snapshot,
                output_snapshot=None,
                error_message=error_message,
            )
            db.add(failed_log)
            db.commit()
            raise AiGenerationError("No pudimos generar el plan con IA en este momento.")

        provider = "fallback"
        log_status = "fallback"
        raw_payload = _build_deterministic_fallback_plan(user, ctx)

    sanitized_payload, plan_status = _enforce_guardrails(raw_payload, ctx)
    latency_ms = int((time.perf_counter() - started) * 1000)

    log_entry = AiExecutionLog(
        user_id=user.id,
        agent_id=agent.id if agent else None,
        agent_key=agent_key,
        agent_version=agent_version,
        trigger_action=trigger_action,
        model_name=model_name if provider == "gemini" else f"{model_name} (fallback)",
        provider=provider,
        status=log_status,
        latency_ms=latency_ms,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        prompt_snapshot=prompt_snapshot,
        output_snapshot=sanitized_payload.model_dump(mode="json"),
        error_message=error_message,
    )
    db.add(log_entry)
    db.flush()

    return OrchestratedPlanResult(
        payload=sanitized_payload,
        plan_status=plan_status,
        agent_key=agent_key,
        agent_version=agent_version,
        generation_mode=provider,
        execution_log=log_entry,
    )
