"""Servicios de Coach IA conversacional (`coach_chat`) y revisor semanal (`weekly_reviewer`)."""

from __future__ import annotations

import json
import logging

from google import genai
from google.genai import types
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.ai_agent import AgentTriggerAction, AiAgent
from app.models.ai_execution_log import AiExecutionLog
from app.models.training_plan import SessionStatus
from app.models.user import User
from app.schemas.coach import CoachChatResponse, WeeklyReviewResponse
from app.services import (
    muscle_progress_service,
    profile_service,
    readiness_service,
    training_plan_service,
)
from app.services.clinical_rules import build_safety_verdict
from app.services.training_plan_service import PlanNotFoundError

logger = logging.getLogger("kallpatrain.coach")


def _resolve_agent(db: Session, key: str, trigger: AgentTriggerAction) -> AiAgent | None:
    agent = db.scalar(select(AiAgent).where(AiAgent.key == key, AiAgent.is_active.is_(True)))
    if agent is None:
        agent = db.scalar(
            select(AiAgent).where(
                AiAgent.trigger_action == trigger,
                AiAgent.is_active.is_(True),
            )
        )
    return agent


def _call_gemini_text(
    *,
    system_prompt: str,
    user_prompt: str,
    model_name: str = "gemini-2.5-flash",
    temperature: float = 0.25,
    max_tokens: int = 900,
    json_mode: bool = False,
) -> str | None:
    settings = get_settings()
    if not settings.gemini_api_key:
        return None
    try:
        client = genai.Client(api_key=settings.gemini_api_key)
        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=temperature,
            max_output_tokens=max_tokens,
            response_mime_type="application/json" if json_mode else "text/plain",
        )
        response = client.models.generate_content(
            model=model_name,
            contents=user_prompt,
            config=config,
        )
        text = (response.text or "").strip()
        return text or None
    except Exception as exc:
        logger.warning("Gemini fallback activado en coach_service: %s", exc)
        return None


def chat_with_coach(db: Session, user: User, message: str) -> CoachChatResponse:
    """Responde dudas del atleta con contexto de lesiones, plan y readiness."""
    summary = profile_service.get_onboarding_summary(db, user)
    safety = build_safety_verdict(summary)
    today_readiness = readiness_service.get_today(db, user)
    agent = _resolve_agent(db, "coach_chat", AgentTriggerAction.ON_CHAT_COACH)

    try:
        plan = training_plan_service.get_current_plan(db, user)
        plan_desc = f"{plan.title} ({len(plan.sessions)} sesiones, {sum(1 for s in plan.sessions if s.status == SessionStatus.COMPLETED)} completadas)"
    except PlanNotFoundError:
        plan = None
        plan_desc = "Sin plan generado todavía"

    active_lims = [
        f"{l.injury_tag.name} ({l.severity.value}, dolor {l.current_pain_level}/10)"
        for l in summary.limitations
        if l.is_active
    ]
    safety_note = safety.summary_es() if (active_lims or safety.medical_clearance_required) else None

    system_prompt = (
        agent.system_prompt
        if agent
        else (
            "Eres el Coach IA de KallpaTrain. Responde en español claro, empático y accionable. "
            "NUNCA recomiendes ejercicios contraindicados ni ignores el piso clínico."
        )
    )
    decision_obj = (
        today_readiness.get("decision")
        if isinstance(today_readiness, dict)
        else getattr(today_readiness, "decision", None)
    )
    decision_label = (
        decision_obj.decision.value
        if decision_obj is not None
        else "sin check-in"
    )
    user_prompt = (
        f"Atleta: {user.full_name or user.email}\n"
        f"Plan actual: {plan_desc}\n"
        f"Molestias activas: {', '.join(active_lims) if active_lims else 'ninguna'}\n"
        f"Piso clínico: {safety.summary_es()}\n"
        f"Readiness de hoy: {decision_label}\n"
        f"Pregunta del atleta: {message.strip()}"
    )

    llm_reply = _call_gemini_text(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        model_name=agent.model_name if agent else "gemini-2.5-flash",
        temperature=float(agent.temperature) if agent else 0.25,
        max_tokens=agent.max_tokens if agent else 900,
    )

    if llm_reply:
        reply = llm_reply
        mode = "llm"
    else:
        mode = "fallback"
        q = message.lower()
        if any(k in q for k in ("dolor", "molest", "rodilla", "aquiles", "lesion", "lesión", "correr")):
            if not safety.running_allowed:
                reply = (
                    f"Prioridad clínica: hoy mantenemos la carrera en pausa ({safety.run_hold_reason}). "
                    "Haz tu bloque protector de movilidad/fuerza de bajo impacto y registra tu check-in diario para reevaluar."
                )
            elif safety.easy_run_only:
                reply = (
                    "Con tus molestias activas solo autorizamos trote suave Z2 o CACO controlado, evitando saltos e intervalos. "
                    "Si el dolor sube de 2/10 durante la sesión, detente y pasa a movilidad."
                )
            else:
                reply = (
                    "Tu piso clínico permite entrenar con normalidad respetando técnica limpia y calentamiento articular. "
                    "Si algún ejercicio te molesta, usa el botón 'Cambiar' dentro de la sesión para elegir una variante segura."
                )
        elif any(k in q for k in ("cambiar", "sustitu", "equipo", "mancuerna", "banda")):
            reply = (
                "Dentro del reproductor de entrenamiento puedes tocar el ícono de intercambio junto al título del ejercicio "
                "para sustituirlo al instante por otra variante segura compatible con tu equipo y lesiones."
            )
        else:
            reply = (
                f"Estado actual ({plan_desc}): {safety.summary_es()}. "
                "Completa tu sesión guiada paso a paso anotando peso/reps y al cerrar el día actualiza tu RPE para ajustar la Semana siguiente."
            )

    db.add(
        AiExecutionLog(
            user_id=user.id,
            agent_id=agent.id if agent else None,
            plan_id=plan.id if plan else None,
            agent_key=agent.key if agent else "coach_chat",
            agent_version=agent.version if agent else 1,
            trigger_action=AgentTriggerAction.ON_CHAT_COACH.value,
            model_name=agent.model_name if agent else "gemini-2.5-flash",
            provider="gemini" if mode == "llm" else "fallback",
            status="success",
            prompt_snapshot={"prompt": user_prompt},
            output_snapshot={"reply": reply},
        )
    )
    db.commit()

    return CoachChatResponse(
        reply=reply,
        agent_key=agent.key if agent else "coach_chat",
        generation_mode=mode,
        safety_note=safety_note,
    )


def generate_weekly_review(db: Session, user: User) -> WeeklyReviewResponse:
    """Genera el resumen semanal de adherencia y Mapa Muscular vía weekly_reviewer."""
    agent = _resolve_agent(db, "weekly_reviewer", AgentTriggerAction.MANUAL)
    body_progress = muscle_progress_service.get_body_progress(db, user)
    summary = profile_service.get_onboarding_summary(db, user)
    safety = build_safety_verdict(summary)

    try:
        plan = training_plan_service.get_current_plan(db, user)
        total = len(plan.sessions)
        completed = sum(1 for s in plan.sessions if s.status == SessionStatus.COMPLETED)
        max_pain = max((s.athlete_pain_level or 0 for s in plan.sessions if s.athlete_pain_level is not None), default=0)
    except PlanNotFoundError:
        plan = None
        total = 0
        completed = 0
        max_pain = 0

    sorted_zones = sorted(body_progress.zones, key=lambda z: z.score_pct, reverse=True)
    top_zone = sorted_zones[0] if sorted_zones else None
    low_zone = sorted_zones[-1] if sorted_zones else None

    highlights = [
        f"Adherencia semanal: {completed}/{total} sesiones completadas."
        if total > 0
        else "Aún no generas tu microciclo semanal.",
        (
            f"Zona más estimulada: {top_zone.label} ({top_zone.score_pct:.1f}%)."
            if top_zone
            else "Mapa muscular listo para registrar tu primera sesión."
        ),
        f"Nivel global en Mapa Muscular: Nv {body_progress.level_number} ({body_progress.level_label}).",
    ]
    recommendations: list[str] = []
    if low_zone and low_zone.score_pct < 15:
        recommendations.append(
            f"Refuerza {low_zone.label} ({low_zone.score_pct:.1f}%) la próxima semana para equilibrar tu desarrollo."
        )
    if not safety.running_allowed:
        recommendations.append(
            f"Mantén carrera en pausa ({safety.run_hold_reason}) y prioriza movilidad + fuerza protectora."
        )
    elif max_pain <= 1 and completed >= 1:
        recommendations.append(
            "Dolor controlado: puedes usar el botón 'Semana N+1' en Mi Plan para progresar carga gradualmente."
        )
    else:
        recommendations.append(
            "Registra tu check-in diario y sensaciones post-sesión para que la IA calibre mejor tu carga."
        )

    fallback_summary = (
        f"Llevas {completed} de {total} sesiones completadas esta semana "
        f"con nivel global {body_progress.level_label} ({body_progress.overall_score_pct:.1f}%)."
        if total > 0
        else "Genera tu plan semanal IA para comenzar a medir tu adherencia y progreso muscular."
    )

    user_prompt = (
        f"Atleta: {user.full_name or user.email}\n"
        f"Cumplimiento: {completed}/{total} sesiones | Dolor máx: {max_pain}/10\n"
        f"Mapa muscular: global {body_progress.overall_score_pct:.1f}% | top={top_zone.label if top_zone else '-'} | baja={low_zone.label if low_zone else '-'}\n"
        f"Piso clínico: {safety.summary_es()}\n"
        "Responde JSON con llaves: summary (string), highlights (list[str]), recommendations (list[str])."
    )
    llm_raw = _call_gemini_text(
        system_prompt=agent.system_prompt if agent else "Eres el revisor semanal de KallpaTrain.",
        user_prompt=user_prompt,
        model_name=agent.model_name if agent else "gemini-2.5-flash",
        temperature=float(agent.temperature) if agent else 0.30,
        max_tokens=agent.max_tokens if agent else 1000,
        json_mode=True,
    )

    mode = "fallback"
    final_summary = fallback_summary
    if llm_raw:
        try:
            parsed = json.loads(llm_raw)
            if isinstance(parsed.get("summary"), str) and parsed["summary"].strip():
                final_summary = parsed["summary"].strip()
            if isinstance(parsed.get("highlights"), list) and parsed["highlights"]:
                highlights = [str(x) for x in parsed["highlights"][:4]]
            if isinstance(parsed.get("recommendations"), list) and parsed["recommendations"]:
                recommendations = [str(x) for x in parsed["recommendations"][:4]]
            mode = "llm"
        except Exception:
            mode = "fallback"

    db.add(
        AiExecutionLog(
            user_id=user.id,
            agent_id=agent.id if agent else None,
            plan_id=plan.id if plan else None,
            agent_key=agent.key if agent else "weekly_reviewer",
            agent_version=agent.version if agent else 1,
            trigger_action=AgentTriggerAction.MANUAL.value,
            model_name=agent.model_name if agent else "gemini-2.5-flash",
            provider="gemini" if mode == "llm" else "fallback",
            status="success",
            prompt_snapshot={"prompt": user_prompt},
            output_snapshot={"summary": final_summary},
        )
    )
    db.commit()

    return WeeklyReviewResponse(
        summary=final_summary,
        highlights=highlights,
        recommendations=recommendations,
        completed_sessions=completed,
        total_sessions=total,
        agent_key=agent.key if agent else "weekly_reviewer",
        generation_mode=mode,
    )
