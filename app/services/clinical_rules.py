"""Reglas clínicas deterministas de seguridad para el motor de planes.

Este módulo es la fuente de verdad del "piso duro" de seguridad: no depende del
LLM y no puede ser relajado por él. La IA puede ser más conservadora que este
veredicto, nunca menos.

Corrige la brecha detectada en la auditoría: antes la restricción de impacto
dependía únicamente del dolor autoreportado (``max_active_pain > 0``), por lo
que una lesión activa con dolor 0/10 permitía prescribir carrera e impacto alto.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.models.exercise import Exercise, ExerciseCategory

IMPACT_ORDER = {"low": 0, "moderate": 1, "high": 2}
IMPACT_LABELS_ES = {"low": "bajo", "moderate": "moderado", "high": "alto"}
RUN_CLEARANCE_ORDER = {"full": 0, "easy_only": 1, "blocked": 2}

# Lesiones en las que la carga de carrera es un agravante primario.
RUN_HOLD_INJURIES = frozenset(
    {
        "knee_anterior",
        "knee_lateral",
        "achilles_calf",
        "shin_splints",
        "ankle_instability",
    }
)

# Tope de impacto base con la lesión activa, asumiendo dolor 0 y severidad leve.
BASE_IMPACT_CAP: dict[str, str] = {
    "knee_anterior": "low",
    "knee_lateral": "low",
    "achilles_calf": "low",
    "shin_splints": "low",
    "ankle_instability": "low",
    "hip_glute": "moderate",
    "lower_back": "moderate",
    "shoulder_impingement": "moderate",
    "wrist_elbow": "moderate",
}

# Únicos slugs de carrera autorizados cuando el veredicto es "easy_only".
EASY_RUN_SLUGS = frozenset({"rodaje-facil-z2", "progresion-correr-caminar"})


@dataclass(frozen=True)
class InjuryConstraint:
    """Restricción derivada de una molestia activa concreta."""

    slug: str
    name: str
    severity: str
    pain_level: int
    impact_cap: str
    run_clearance: str
    max_rpe: int
    reason: str


@dataclass(frozen=True)
class SafetyVerdict:
    """Piso de seguridad agregado de todas las molestias + PAR-Q."""

    impact_cap: str = "high"
    run_clearance: str = "full"
    max_rpe: int = 9
    max_pain: int = 0
    active_injury_ids: frozenset[int] = frozenset()
    constraints: tuple[InjuryConstraint, ...] = ()
    reasons: tuple[str, ...] = ()
    medical_clearance_required: bool = False

    @property
    def running_allowed(self) -> bool:
        """True si algún tipo de carrera es prescribible con este veredicto."""
        if self.run_clearance == "blocked":
            return False
        if self.run_clearance == "easy_only":
            return True
        # Con autorización completa, el tope de impacto global sigue mandando:
        # toda la carrera del catálogo es de impacto moderado o alto.
        return self.allows_impact("moderate")

    @property
    def easy_run_only(self) -> bool:
        return self.run_clearance == "easy_only"

    @property
    def run_hold_reason(self) -> str:
        names = [
            c.name
            for c in self.constraints
            if c.run_clearance == "blocked" or (c.slug in RUN_HOLD_INJURIES and self.easy_run_only)
        ]
        if not names:
            names = [c.name for c in self.constraints]
        unique = list(dict.fromkeys(names))
        return ", ".join(unique) if unique else "molestia activa"

    def allows_run_slug(self, slug: str) -> bool:
        if self.run_clearance == "blocked":
            return False
        if self.run_clearance == "easy_only":
            return slug in EASY_RUN_SLUGS
        return True

    def allows_impact(self, impact_level: str | None) -> bool:
        current = (impact_level or "low").lower()
        return IMPACT_ORDER.get(current, 0) <= IMPACT_ORDER.get(self.impact_cap, 2)

    def summary_es(self) -> str:
        parts = [
            f"tope de impacto {IMPACT_LABELS_ES.get(self.impact_cap, self.impact_cap)}",
            f"RPE máximo {self.max_rpe}/10",
        ]
        if self.run_clearance == "blocked":
            parts.append("carrera PROHIBIDA (en pausa)")
        elif self.run_clearance == "easy_only":
            parts.append("solo trote suave Z2, sin intervalos ni cuestas")
        elif not self.allows_impact("moderate"):
            parts.append("sin carrera ni impacto moderado")
        else:
            parts.append("carrera permitida")
        if self.reasons:
            parts.append("motivos: " + "; ".join(self.reasons))
        return ". ".join(parts) + "."


def _severity_value(severity: object) -> str:
    if hasattr(severity, "value"):
        return str(severity.value)
    return str(severity)


def _constraint_for(
    *,
    slug: str,
    name: str,
    severity: str,
    pain_level: int,
) -> InjuryConstraint:
    run_hold = slug in RUN_HOLD_INJURIES
    base_cap = BASE_IMPACT_CAP.get(slug, "moderate")

    if severity == "severe" or pain_level >= 3:
        impact_cap = "low"
        run_clearance = "blocked" if run_hold else "full"
        max_rpe = 6
        reason = f"{name}: dolor {pain_level}/10 o severidad alta"
    elif severity == "moderate" or pain_level >= 1:
        impact_cap = "low"
        run_clearance = "blocked" if run_hold else "full"
        max_rpe = 7
        reason = f"{name}: molestia activa (dolor {pain_level}/10, severidad {severity})"
    else:
        impact_cap = base_cap
        run_clearance = "easy_only" if run_hold else "full"
        max_rpe = 8
        reason = f"{name}: molestia leve sin dolor, mantenemos carga protectora"

    return InjuryConstraint(
        slug=slug,
        name=name,
        severity=severity,
        pain_level=pain_level,
        impact_cap=impact_cap,
        run_clearance=run_clearance,
        max_rpe=max_rpe,
        reason=reason,
    )


def build_safety_verdict(summary: object) -> SafetyVerdict:
    """Calcula el piso de seguridad a partir del resumen de onboarding.

    Acepta cualquier objeto con ``limitations`` y ``profile`` para poder testear
    la lógica sin base de datos.
    """
    limitations = list(getattr(summary, "limitations", []) or [])
    active = [lim for lim in limitations if getattr(lim, "is_active", False)]
    profile = getattr(summary, "profile", None)
    medical_required = bool(getattr(profile, "medical_clearance_required", False))
    max_pain = max((int(getattr(lim, "current_pain_level", 0) or 0) for lim in active), default=0)

    constraints: list[InjuryConstraint] = []
    reasons: list[str] = []
    impact_cap = "high"
    run_clearance = "full"
    max_rpe = 9

    for lim in active:
        tag = getattr(lim, "injury_tag", None)
        slug = str(getattr(tag, "slug", "") or "")
        name = str(getattr(tag, "name", "") or slug or "molestia")
        severity = _severity_value(getattr(lim, "severity", "mild"))
        pain = int(getattr(lim, "current_pain_level", 0) or 0)
        constraint = _constraint_for(
            slug=slug,
            name=name,
            severity=severity,
            pain_level=pain,
        )
        constraints.append(constraint)
        reasons.append(constraint.reason)
        if IMPACT_ORDER[constraint.impact_cap] < IMPACT_ORDER[impact_cap]:
            impact_cap = constraint.impact_cap
        if RUN_CLEARANCE_ORDER[constraint.run_clearance] > RUN_CLEARANCE_ORDER[run_clearance]:
            run_clearance = constraint.run_clearance
        max_rpe = min(max_rpe, constraint.max_rpe)

    if medical_required:
        reasons.append("PAR-Q positivo: requiere autorización médica antes de progresar")
        if IMPACT_ORDER["low"] < IMPACT_ORDER[impact_cap]:
            impact_cap = "low"
        if RUN_CLEARANCE_ORDER["easy_only"] > RUN_CLEARANCE_ORDER[run_clearance]:
            run_clearance = "easy_only"
        max_rpe = min(max_rpe, 6)

    if max_pain >= 3:
        if IMPACT_ORDER["low"] < IMPACT_ORDER[impact_cap]:
            impact_cap = "low"
        max_rpe = min(max_rpe, 6)

    return SafetyVerdict(
        impact_cap=impact_cap,
        run_clearance=run_clearance,
        max_rpe=max_rpe,
        max_pain=max_pain,
        active_injury_ids=frozenset(
            int(getattr(lim, "injury_tag_id", 0) or 0) for lim in active
        ),
        constraints=tuple(constraints),
        reasons=tuple(reasons),
        medical_clearance_required=medical_required,
    )


def evaluate_exercise(exercise: Exercise, verdict: SafetyVerdict) -> tuple[bool, str | None]:
    """Devuelve (permitido, motivo_de_bloqueo) para un ejercicio concreto."""
    if exercise.is_technical_variant:
        return False, "variante técnica (no prescriptible en plan base)"

    contraindications = set(exercise.contraindicated_injury_ids or [])
    if contraindications & set(verdict.active_injury_ids):
        return False, "contraindicado para una molestia activa"

    if exercise.category == ExerciseCategory.RUNNING:
        if verdict.run_clearance == "blocked":
            return False, "carrera en pausa por molestia activa"
        # Con autorización de trote suave el impacto de la carrera se acepta a
        # propósito (es la dosis terapéutica), pero nada más agresivo.
        if verdict.run_clearance == "easy_only":
            if exercise.slug in EASY_RUN_SLUGS:
                return True, None
            return False, "solo trote suave Z2 mientras dure la molestia"
        # run_clearance == "full": el tope de impacto global sigue aplicando.

    if not verdict.allows_impact(exercise.impact_level):
        return False, (
            f"impacto {IMPACT_LABELS_ES.get((exercise.impact_level or 'low').lower(), 'alto')} "
            f"sobre el tope {IMPACT_LABELS_ES.get(verdict.impact_cap, verdict.impact_cap)}"
        )

    if int(exercise.pain_threshold_max or 0) < verdict.max_pain:
        return False, "umbral de dolor superado"

    return True, None


def exercise_allowed(exercise: Exercise, verdict: SafetyVerdict) -> bool:
    return evaluate_exercise(exercise, verdict)[0]
