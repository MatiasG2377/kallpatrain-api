from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.exercise import Exercise, ExerciseCategory, MovementPattern
from app.models.muscle_progress import MuscleProgress
from app.models.training_plan import (
    SessionBlockType,
    SessionStatus,
    TrainingPlan,
    TrainingSession,
)
from app.models.user import User
from app.schemas.training_plan import BodyMuscleZonePublic, BodyProgressSummaryPublic

DECAY_GRACE_DAYS = 7
DAILY_DECAY_PCT = 0.35

BODY_ZONES: tuple[tuple[str, str], ...] = (
    ("chest", "Pecho"),
    ("shoulders", "Hombros"),
    ("arms", "Brazos"),
    ("back", "Espalda"),
    ("core", "Core"),
    ("glutes", "Glúteos"),
    ("legs", "Piernas"),
    ("cardio", "Cardio / Base Aeróbica"),
)


def _zones_for_exercise(exercise: Exercise | None) -> tuple[set[str], set[str]]:
    """Mapea un ejercicio a sus zonas corporales primarias y secundarias del mapa anatómico."""
    if exercise is None:
        return set(), set()

    primary: set[str] = set()
    secondary: set[str] = set()

    mg = (exercise.muscle_group or "").lower()
    if mg in ("pecho", "chest"):
        primary.add("chest")
    elif mg in ("brazos", "arms"):
        primary.add("arms")
    elif mg in ("hombros", "shoulders"):
        primary.add("shoulders")
    elif mg in ("espalda", "back"):
        primary.add("back")
    elif mg in ("core",):
        primary.add("core")
    elif mg in ("gluteos", "glutes"):
        primary.add("glutes")
    elif mg in ("piernas", "legs"):
        primary.add("legs")
    elif mg in ("cardio",):
        primary.add("cardio")

    def _classify_tokens(tokens: list[str], target: set[str]) -> None:
        joined = " ".join(t.lower() for t in tokens)
        if any(k in joined for k in ("pectoral", "pecho")):
            target.add("chest")
        if any(k in joined for k in ("deltoide", "hombro")):
            target.add("shoulders")
        if any(k in joined for k in ("bíceps", "biceps", "tríceps", "triceps", "antebrazo", "brazos")):
            target.add("arms")
        if any(k in joined for k in ("dorsal", "romboide", "espalda", "trapecio")):
            target.add("back")
        if any(k in joined for k in ("core", "oblicuo", "transverso", "abdom")):
            target.add("core")
        if any(k in joined for k in ("glúteo", "gluteo", "cadera", "fascia")):
            target.add("glutes")
        if any(k in joined for k in ("cuádriceps", "cuadriceps", "isquio", "pantorrilla", "sóleo", "soleo", "tobillo", "rodilla", "tendón", "tren inferior")):
            target.add("legs")
        if any(k in joined for k in ("aeróbico", "aerobico", "vo2", "cardio")):
            target.add("cardio")

    _classify_tokens(list(exercise.primary_muscles or []), primary)
    _classify_tokens(list(exercise.secondary_muscles or []), secondary)

    if not primary:
        if exercise.category == ExerciseCategory.RUNNING or exercise.movement_pattern == MovementPattern.LOCOMOTION:
            primary.add("cardio")
            secondary.update({"legs", "glutes"})
        elif exercise.category == ExerciseCategory.CORE or exercise.movement_pattern == MovementPattern.CORE:
            primary.add("core")
        elif exercise.movement_pattern == MovementPattern.PUSH:
            primary.add("chest")
            secondary.update({"arms", "shoulders"})
        elif exercise.movement_pattern == MovementPattern.PULL:
            primary.add("back")
            secondary.add("arms")
        else:
            primary.add("legs")
            secondary.add("glutes")

    secondary -= primary
    return primary, secondary


def _apply_decay(score: float, last_trained_at: datetime | None, now: datetime) -> float:
    if score <= 0 or last_trained_at is None:
        return max(0.0, score)
    last_utc = last_trained_at if last_trained_at.tzinfo else last_trained_at.replace(tzinfo=UTC)
    days_elapsed = max(0, (now - last_utc).days)
    if days_elapsed <= DECAY_GRACE_DAYS:
        return score
    decay = (days_elapsed - DECAY_GRACE_DAYS) * DAILY_DECAY_PCT
    return max(0.0, round(score - decay, 2))


def apply_session_progress(
    db: Session,
    user: User,
    session_row: TrainingSession,
) -> None:
    """Incrementa progreso muscular de forma realista y con decaimiento previo al completar sesión."""
    if session_row.status != SessionStatus.COMPLETED or session_row.muscle_progress_applied:
        return

    now = datetime.now(UTC)
    zone_stimulus: dict[str, tuple[int, bool]] = {}
    for item in session_row.items:
        # Los bloques RAMP son calentamiento articular y no cuentan como carga de fuerza muscular.
        if item.block_type == SessionBlockType.RAMP:
            continue
        primary, secondary = _zones_for_exercise(item.exercise)
        sets = max(1, item.sets)
        for z in primary:
            prev_sets, _ = zone_stimulus.get(z, (0, False))
            zone_stimulus[z] = (prev_sets + sets, True)
        for z in secondary:
            prev_sets, is_prim = zone_stimulus.get(z, (0, False))
            zone_stimulus[z] = (prev_sets + max(1, sets // 2), is_prim)

    if not zone_stimulus:
        session_row.muscle_progress_applied = True
        return

    rpe_factor = 0.85 + ((session_row.athlete_rpe or session_row.target_rpe or 6) / 10.0) * 0.30

    existing_rows = {
        row.muscle_group: row
        for row in db.scalars(
            select(MuscleProgress).where(MuscleProgress.user_id == user.id)
        ).all()
    }

    for zone_key, (stim_sets, is_primary) in zone_stimulus.items():
        row = existing_rows.get(zone_key)
        if row is None:
            row = MuscleProgress(
                user_id=user.id,
                muscle_group=zone_key,
                score_pct=Decimal("0.00"),
                sessions_count=0,
                total_effective_sets=0,
            )
            db.add(row)

        current = _apply_decay(float(row.score_pct), row.last_trained_at, now)
        # Avance coherente: ~3-4.2% en zona primaria por sesión (~6-8 semanas para alcanzar 50%).
        base_gain = (2.8 + min(stim_sets, 8) * 0.18) if is_primary else (1.0 + min(stim_sets, 6) * 0.10)
        diminishing = 1.0 - 0.35 * (current / 100.0)
        gain = min(4.5 if is_primary else 1.8, base_gain * rpe_factor * diminishing)

        next_score = min(100.0, round(current + gain, 2))
        row.score_pct = Decimal(f"{next_score:.2f}")
        row.sessions_count += 1
        row.total_effective_sets += stim_sets
        row.last_trained_at = now

    session_row.muscle_progress_applied = True
    db.add(session_row)


def get_body_progress(db: Session, user: User) -> BodyProgressSummaryPublic:
    """Devuelve los porcentajes actuales (con decaimiento vivo) para el mapa corporal gamificado."""
    now = datetime.now(UTC)
    rows_by_zone = {
        row.muscle_group: row
        for row in db.scalars(
            select(MuscleProgress).where(MuscleProgress.user_id == user.id)
        ).all()
    }

    completed_count = (
        db.query(TrainingSession)
        .join(TrainingPlan, TrainingPlan.id == TrainingSession.plan_id)
        .filter(
            TrainingPlan.user_id == user.id,
            TrainingSession.status == SessionStatus.COMPLETED,
        )
        .count()
    )

    zones: list[BodyMuscleZonePublic] = []
    for zone_key, label in BODY_ZONES:
        row = rows_by_zone.get(zone_key)
        if row is None:
            zones.append(
                BodyMuscleZonePublic(
                    zone_key=zone_key,
                    label=label,
                    score_pct=0.0,
                    sessions_count=0,
                    total_effective_sets=0,
                    days_since_trained=None,
                    trend="untrained",
                    last_trained_at=None,
                )
            )
            continue

        last_utc = (
            row.last_trained_at
            if row.last_trained_at and row.last_trained_at.tzinfo
            else (row.last_trained_at.replace(tzinfo=UTC) if row.last_trained_at else None)
        )
        days_since = max(0, (now - last_utc).days) if last_utc else None
        effective_score = _apply_decay(float(row.score_pct), row.last_trained_at, now)

        if effective_score <= 0.0:
            trend = "untrained"
        elif days_since is not None and days_since > DECAY_GRACE_DAYS:
            trend = "decaying"
        elif days_since is not None and days_since <= 2:
            trend = "growing"
        else:
            trend = "active"

        zones.append(
            BodyMuscleZonePublic(
                zone_key=zone_key,
                label=label,
                score_pct=effective_score,
                sessions_count=row.sessions_count,
                total_effective_sets=row.total_effective_sets,
                days_since_trained=days_since,
                trend=trend,
                last_trained_at=row.last_trained_at,
            )
        )

    overall = round(sum(z.score_pct for z in zones) / len(zones), 1)
    if overall >= 70:
        level_num, level_lbl = 5, "Nivel 5 · Élite Híbrido"
    elif overall >= 50:
        level_num, level_lbl = 4, "Nivel 4 · Atleta Consolidado"
    elif overall >= 30:
        level_num, level_lbl = 3, "Nivel 3 · En Progresión"
    elif overall >= 10:
        level_num, level_lbl = 2, "Nivel 2 · En Construcción"
    else:
        level_num, level_lbl = 1, "Nivel 1 · Despertando"

    return BodyProgressSummaryPublic(
        overall_score_pct=overall,
        level_number=level_num,
        level_label=level_lbl,
        total_completed_sessions=completed_count,
        decay_grace_days=DECAY_GRACE_DAYS,
        zones=zones,
    )
