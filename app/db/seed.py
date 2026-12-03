"""Seeder idempotente para catálogos base y datos completos de desarrollo."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
import logging
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.chest_library_data import build_chest_library
from app.db.comprehensive_library_data import (
    EXISTING_SLUG_ENRICHMENTS,
    build_comprehensive_library,
    build_warmup_templates,
)
from app.db.session import SessionLocal
from app.models.ai_agent import AgentTriggerAction, AiAgent
from app.models.athlete_metric import AthleteMetric, MetricSource, MetricType
from app.models.equipment import Equipment, EquipmentCategory, UserEquipment
from app.models.exercise import (
    Exercise,
    ExerciseCategory,
    ExerciseTrackingType,
    MovementPattern,
    WarmupTemplate,
)
from app.models.limitation import InjuryTag, LimitationSeverity, UserLimitation
from app.models.race_event import RacePriority, UserRaceEvent
from app.models.upcoming_race import UpcomingRace
from app.models.user import User, UserRole
from app.models.user_profile import (
    BiologicalSex,
    CoachingTone,
    ExperienceLevel,
    NutritionFocus,
    OccupationActivityLevel,
    PreferredTrainingWindow,
    RaceDistance,
    TrainingGoal,
    TrainingLocation,
    UnitSystem,
    UserProfile,
)

logger = logging.getLogger(__name__)

DEFAULT_DEV_PASSWORD = "Password123!"

DEFAULT_EQUIPMENT: list[tuple[str, str, EquipmentCategory]] = [
    ("bodyweight", "Peso corporal (sin equipo)", EquipmentCategory.STRENGTH),
    ("resistance_bands", "Bandas de resistencia", EquipmentCategory.REHAB),
    ("foam_roller", "Rodillo de espuma / Foam roller", EquipmentCategory.REHAB),
    ("dumbbells", "Mancuernas", EquipmentCategory.STRENGTH),
    ("barbell_rack", "Barra y discos / Rack doméstico", EquipmentCategory.STRENGTH),
    ("kettlebell", "Kettlebell / Pesa rusa", EquipmentCategory.STRENGTH),
    ("pullup_bar", "Barra de dominadas", EquipmentCategory.STRENGTH),
    ("bench_box", "Banco o cajón / Escalón", EquipmentCategory.STRENGTH),
    ("rings", "Anillas de gimnasia", EquipmentCategory.STRENGTH),
    ("trx", "TRX / Entrenador de suspensión", EquipmentCategory.STRENGTH),
    ("parallettes", "Paralelas bajas / Parallettes", EquipmentCategory.STRENGTH),
    ("medicine_ball", "Balón medicinal", EquipmentCategory.STRENGTH),
    ("weighted_backpack", "Chaleco o mochila lastrada", EquipmentCategory.STRENGTH),
    ("weighted_vest", "Chaleco lastrado", EquipmentCategory.STRENGTH),
    ("weight_plate", "Disco suelto", EquipmentCategory.STRENGTH),
    ("landmine", "Barra con soporte landmine", EquipmentCategory.STRENGTH),
    ("exercise_ball", "Pelota de estabilidad / Fitball", EquipmentCategory.REHAB),
    ("towel", "Toalla deslizante o de agarre", EquipmentCategory.REHAB),
    ("wall", "Pared despejada", EquipmentCategory.REHAB),
    ("jump_rope", "Cuerda para saltar", EquipmentCategory.CARDIO),
    ("treadmill", "Cinta de correr", EquipmentCategory.CARDIO),
    ("stationary_bike", "Bicicleta estática", EquipmentCategory.CARDIO),
    ("gps_watch", "Reloj deportivo / GPS", EquipmentCategory.WEARABLE),
]

DEFAULT_INJURY_TAGS: list[tuple[str, str, str]] = [
    ("knee_lateral", "Dolor lateral de rodilla / cintilla iliotibial", "knee"),
    ("knee_anterior", "Dolor anterior de rodilla / tendón rotuliano", "knee"),
    ("ankle_instability", "Tobillo sensible o esguince previo", "ankle"),
    ("achilles_calf", "Tendón de Aquiles o sobrecarga de pantorrilla", "ankle"),
    ("shin_splints", "Periostitis tibial", "lower_leg"),
    ("hip_glute", "Cadera o glúteo medio débil", "hip"),
    ("lower_back", "Molestia lumbar", "back"),
    ("shoulder_impingement", "Hombro sensible / pinzamiento", "shoulder"),
    ("wrist_elbow", "Muñeca o codo sensible", "arm"),
]


def ensure_default_catalogs(db: Session) -> None:
    """Inserta los catálogos iniciales solo si faltan por slug."""
    existing_equipment = set(db.scalars(select(Equipment.slug)).all())
    for slug, name, category in DEFAULT_EQUIPMENT:
        if slug not in existing_equipment:
            db.add(Equipment(slug=slug, name=name, category=category, is_active=True))

    existing_injuries = set(db.scalars(select(InjuryTag.slug)).all())
    for slug, name, body_region in DEFAULT_INJURY_TAGS:
        if slug not in existing_injuries:
            db.add(
                InjuryTag(
                    slug=slug,
                    name=name,
                    body_region=body_region,
                    is_active=True,
                )
            )

    db.commit()


def _get_or_create_user(
    db: Session,
    *,
    email: str,
    full_name: str,
    role: UserRole,
) -> tuple[User, bool]:
    existing = db.scalar(select(User).where(User.email == email))
    if existing is not None:
        return existing, False

    user = User(
        email=email,
        full_name=full_name,
        role=role,
        is_active=True,
        hashed_password=hash_password(DEFAULT_DEV_PASSWORD),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user, True


def _seed_demo_athlete(db: Session) -> None:
    """Siembra o actualiza atleta híbrido completo con perfil v2, evolución y temporada."""
    athlete, created = _get_or_create_user(
        db,
        email="atleta@kallpatrain.com",
        full_name="Matías Runner",
        role=UserRole.USER,
    )

    today = date.today()
    now = datetime.now(UTC)

    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == athlete.id))
    if profile is None:
        profile = UserProfile(
            user_id=athlete.id,
            birth_date=date(1998, 5, 15),
            biological_sex=BiologicalSex.MALE,
            height_cm=Decimal("174.00"),
            weight_kg=Decimal("71.80"),
            primary_goal=TrainingGoal.HYBRID_PERFORMANCE,
            training_why="Sentirme fuerte, recuperar mi rodilla y cruzar la meta de 21K sin dolor.",
            coaching_tone=CoachingTone.DIRECT,
            target_race_distance=RaceDistance.HALF_MARATHON,
            target_race_date=today + timedelta(days=120),
            years_training=3,
            strength_experience=ExperienceLevel.INTERMEDIATE,
            running_experience=ExperienceLevel.BEGINNER,
            strength_days_per_week=4,
            running_days_per_week=3,
            strength_weekdays=["mon", "wed", "fri", "sat"],
            running_weekdays=["tue", "thu", "sun"],
            session_duration_minutes=60,
            preferred_training_window=PreferredTrainingWindow.MORNING,
            timezone="America/Lima",
            training_location=TrainingLocation.HOME,
            avg_sleep_hours=Decimal("7.50"),
            sleep_quality=4,
            occupation_activity_level=OccupationActivityLevel.SEDENTARY,
            nutrition_focus=NutritionFocus.PERFORMANCE,
            city_altitude_meters=2850,
            preferred_units=UnitSystem.METRIC,
            notes_for_ai=(
                "Recuperando tolerancia de rodilla y tobillo hacia 21K. "
                "Priorizar progresión gradual y RAMP antes de correr."
            ),
            parq_chest_pain=False,
            parq_dizziness=False,
            parq_heart_condition=False,
            parq_bone_joint_issue=False,
            parq_medical_advice=False,
            medical_clearance_required=False,
            parq_completed_at=now,
            terms_accepted_at=now,
            ai_data_consent_at=now,
            onboarding_step=6,
            onboarding_completed=True,
        )
        db.add(profile)
    elif profile.terms_accepted_at is None:
        profile.training_why = profile.training_why or (
            "Sentirme fuerte, recuperar mi rodilla y cruzar la meta de 21K sin dolor."
        )
        profile.coaching_tone = profile.coaching_tone or CoachingTone.DIRECT
        profile.years_training = profile.years_training if profile.years_training is not None else 3
        profile.strength_weekdays = profile.strength_weekdays or ["mon", "wed", "fri", "sat"]
        profile.running_weekdays = profile.running_weekdays or ["tue", "thu", "sun"]
        profile.preferred_training_window = (
            profile.preferred_training_window or PreferredTrainingWindow.MORNING
        )
        profile.timezone = profile.timezone or "America/Lima"
        profile.avg_sleep_hours = profile.avg_sleep_hours or Decimal("7.50")
        profile.sleep_quality = profile.sleep_quality or 4
        profile.occupation_activity_level = (
            profile.occupation_activity_level or OccupationActivityLevel.SEDENTARY
        )
        profile.nutrition_focus = profile.nutrition_focus or NutritionFocus.PERFORMANCE
        profile.parq_chest_pain = False if profile.parq_chest_pain is None else profile.parq_chest_pain
        profile.parq_dizziness = False if profile.parq_dizziness is None else profile.parq_dizziness
        profile.parq_heart_condition = (
            False if profile.parq_heart_condition is None else profile.parq_heart_condition
        )
        profile.parq_bone_joint_issue = (
            False if profile.parq_bone_joint_issue is None else profile.parq_bone_joint_issue
        )
        profile.parq_medical_advice = (
            False if profile.parq_medical_advice is None else profile.parq_medical_advice
        )
        profile.parq_completed_at = profile.parq_completed_at or now
        profile.terms_accepted_at = now
        profile.ai_data_consent_at = now
        profile.onboarding_step = max(profile.onboarding_step, 6)
        db.add(profile)

    existing_races = db.scalars(
        select(UserRaceEvent).where(UserRaceEvent.user_id == athlete.id)
    ).all()
    if not existing_races:
        db.add_all(
            [
                UserRaceEvent(
                    user_id=athlete.id,
                    event_name="10K de prueba",
                    distance=RaceDistance.TEN_K,
                    event_date=today + timedelta(days=50),
                    priority=RacePriority.B,
                    notes="Test de ritmo intermedio",
                ),
                UserRaceEvent(
                    user_id=athlete.id,
                    event_name="Media Maratón objetivo",
                    distance=RaceDistance.HALF_MARATHON,
                    event_date=today + timedelta(days=120),
                    priority=RacePriority.A,
                    notes="Objetivo principal de temporada",
                ),
            ]
        )

    if not created:
        db.commit()
        return

    eq_by_slug = {eq.slug: eq for eq in db.scalars(select(Equipment)).all()}
    for slug in ("bodyweight", "resistance_bands", "dumbbells", "bench_box", "gps_watch"):
        eq = eq_by_slug.get(slug)
        if eq is not None:
            db.add(UserEquipment(user_id=athlete.id, equipment_id=eq.id))

    inj_by_slug = {tag.slug: tag for tag in db.scalars(select(InjuryTag)).all()}
    if "knee_lateral" in inj_by_slug:
        db.add(
            UserLimitation(
                user_id=athlete.id,
                injury_tag_id=inj_by_slug["knee_lateral"].id,
                severity=LimitationSeverity.MILD,
                current_pain_level=2,
                triggers_notes="Molestia leve al bajar gradas después de tirada larga.",
                is_active=True,
                reported_at=now - timedelta(days=21),
            )
        )
    if "ankle_instability" in inj_by_slug:
        db.add(
            UserLimitation(
                user_id=athlete.id,
                injury_tag_id=inj_by_slug["ankle_instability"].id,
                severity=LimitationSeverity.MILD,
                current_pain_level=0,
                triggers_notes="Esguince antiguo ya estabilizado con trabajo de pantorrilla.",
                is_active=False,
                reported_at=now - timedelta(days=45),
                resolved_at=now - timedelta(days=10),
            )
        )

    historical_metrics: list[tuple[MetricType, str, str, MetricSource, int, str]] = [
        (MetricType.WEIGHT_KG, "73.40", "kg", MetricSource.ONBOARDING, 42, "Peso inicial"),
        (MetricType.WEIGHT_KG, "72.50", "kg", MetricSource.MANUAL, 21, "Semana 3"),
        (MetricType.WEIGHT_KG, "71.80", "kg", MetricSource.MANUAL, 2, "Control actual"),
        (MetricType.WEEKLY_RUN_KM, "8.00", "km", MetricSource.ONBOARDING, 42, "Inicio caminar/trotar"),
        (MetricType.WEEKLY_RUN_KM, "12.50", "km", MetricSource.MANUAL, 21, "3 salidas constantes"),
        (MetricType.WEEKLY_RUN_KM, "16.00", "km", MetricSource.MANUAL, 2, "Base actual"),
        (MetricType.BEST_5K_SECONDS, "1770.00", "seconds", MetricSource.ONBOARDING, 40, "29:30 cómodo"),
        (MetricType.BEST_5K_SECONDS, "1650.00", "seconds", MetricSource.MANUAL, 5, "27:30 en altura"),
        (MetricType.RESTING_HR, "64.00", "bpm", MetricSource.WEARABLE, 42, "Línea base"),
        (MetricType.RESTING_HR, "59.00", "bpm", MetricSource.WEARABLE, 3, "Mejor recuperación"),
        (MetricType.SQUAT_1RM_KG, "75.00", "kg", MetricSource.ONBOARDING, 35, "Estimado inicial"),
        (MetricType.SQUAT_1RM_KG, "82.50", "kg", MetricSource.MANUAL, 4, "Progreso sólido"),
    ]
    for m_type, value, unit, source, days_ago, notes in historical_metrics:
        db.add(
            AthleteMetric(
                user_id=athlete.id,
                metric_type=m_type,
                value=Decimal(value),
                unit=unit,
                source=source,
                notes=notes,
                recorded_at=now - timedelta(days=days_ago),
            )
        )

    db.commit()


def _seed_onboarding_starter(db: Session) -> None:
    """Siembra usuario con onboarding iniciado en paso 1 para probar el wizard."""
    starter, created = _get_or_create_user(
        db,
        email="nuevo@kallpatrain.com",
        full_name="Ana Inicio",
        role=UserRole.USER,
    )
    if not created:
        return

    db.add(
        UserProfile(
            user_id=starter.id,
            height_cm=Decimal("165.00"),
            weight_kg=Decimal("60.00"),
            preferred_units=UnitSystem.METRIC,
            city_altitude_meters=0,
            onboarding_step=1,
            onboarding_completed=False,
        )
    )
    db.add(
        AthleteMetric(
            user_id=starter.id,
            metric_type=MetricType.WEIGHT_KG,
            value=Decimal("60.00"),
            unit="kg",
            source=MetricSource.ONBOARDING,
            notes="Peso inicial registrado en paso 1",
            recorded_at=datetime.now(UTC) - timedelta(days=1),
        )
    )
    db.commit()


def _promote_or_create_admin(db: Session, *, email: str, full_name: str) -> None:
    """Asegura rol ADMIN para cuentas administradoras sin sobrescribir claves existentes."""
    user = db.scalar(select(User).where(User.email == email))
    now = datetime.now(UTC)
    if user is None:
        user = User(
            email=email,
            full_name=full_name,
            role=UserRole.ADMIN,
            is_active=True,
            hashed_password=hash_password(DEFAULT_DEV_PASSWORD),
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    elif user.role != UserRole.ADMIN:
        user.role = UserRole.ADMIN
        db.add(user)
        db.commit()

    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user.id))
    if profile is None:
        db.add(
            UserProfile(
                user_id=user.id,
                primary_goal=TrainingGoal.GENERAL_FITNESS,
                terms_accepted_at=now,
                ai_data_consent_at=now,
                onboarding_step=6,
                onboarding_completed=True,
            )
        )
        db.commit()
    elif profile.terms_accepted_at is None:
        profile.terms_accepted_at = now
        profile.ai_data_consent_at = now
        profile.onboarding_step = max(profile.onboarding_step, 6)
        db.add(profile)
        db.commit()


def _seed_exercises_races_and_agents(db: Session) -> None:
    """Siembra ejercicios base, próximas carreras y plantillas de agentes IA."""
    eq_by_slug = {eq.slug: eq.id for eq in db.scalars(select(Equipment)).all()}
    inj_by_slug = {tag.slug: tag.id for tag in db.scalars(select(InjuryTag)).all()}

    default_exercises = [
        {
            "slug": "sentadilla-libre-caja",
            "name": "Sentadilla libre o a caja",
            "category": ExerciseCategory.STRENGTH,
            "movement_pattern": MovementPattern.SQUAT,
            "difficulty": ExperienceLevel.BEGINNER,
            "primary_muscles": ["cuádriceps", "glúteo mayor"],
            "equipment": ["bodyweight", "dumbbells"],
            "contraindicated": ["knee_anterior"],
            "cues": "Rango cómodo; rodillas siguen la línea de los pies sin colapsar hacia adentro.",
        },
        {
            "slug": "peso-muerto-rumano",
            "name": "Peso muerto rumano",
            "category": ExerciseCategory.STRENGTH,
            "movement_pattern": MovementPattern.HINGE,
            "difficulty": ExperienceLevel.BEGINNER,
            "primary_muscles": ["isquiotibiales", "glúteos"],
            "equipment": ["dumbbells", "barbell_rack", "kettlebell"],
            "contraindicated": ["lower_back"],
            "cues": "Cadera atrás, espalda neutra, tensión controlada en isquios.",
        },
        {
            "slug": "sentadilla-bulgara",
            "name": "Sentadilla búlgara controlada",
            "category": ExerciseCategory.STRENGTH,
            "movement_pattern": MovementPattern.UNILATERAL,
            "difficulty": ExperienceLevel.INTERMEDIATE,
            "primary_muscles": ["cuádriceps", "glúteo medio"],
            "equipment": ["bench_box", "dumbbells"],
            "contraindicated": ["knee_anterior", "knee_lateral"],
            "cues": "Tronco ligeramente inclinado; controla la bajada en 3 segundos.",
        },
        {
            "slug": "flexiones-tyson",
            "name": "Flexiones Tyson",
            "category": ExerciseCategory.STRENGTH,
            "movement_pattern": MovementPattern.PUSH,
            "difficulty": ExperienceLevel.INTERMEDIATE,
            "primary_muscles": ["pectoral", "hombro anterior", "tríceps"],
            "equipment": ["bodyweight"],
            "contraindicated": ["shoulder_impingement", "wrist_elbow"],
            "cues": "Controla el recorrido; usa variante inclinada si pierdes alineación lumbar.",
        },
        {
            "slug": "remo-mancuerna-banda",
            "name": "Remo unilateral con mancuerna o banda",
            "category": ExerciseCategory.STRENGTH,
            "movement_pattern": MovementPattern.PULL,
            "difficulty": ExperienceLevel.BEGINNER,
            "primary_muscles": ["dorsal", "romboides"],
            "equipment": ["dumbbells", "resistance_bands"],
            "contraindicated": [],
            "cues": "Codo hacia la cadera y hombros lejos de las orejas.",
        },
        {
            "slug": "puente-gluteos",
            "name": "Puente de glúteos / Hip thrust",
            "category": ExerciseCategory.REHAB,
            "movement_pattern": MovementPattern.HINGE,
            "difficulty": ExperienceLevel.BEGINNER,
            "primary_muscles": ["glúteo mayor", "isquiotibiales"],
            "equipment": ["bodyweight", "resistance_bands"],
            "contraindicated": [],
            "cues": "Pausa 2 s arriba apretando glúteos sin hiperextender la zona lumbar.",
        },
        {
            "slug": "monster-walk-banda",
            "name": "Monster walk con banda",
            "category": ExerciseCategory.REHAB,
            "movement_pattern": MovementPattern.UNILATERAL,
            "difficulty": ExperienceLevel.BEGINNER,
            "primary_muscles": ["glúteo medio", "estabilizadores de cadera"],
            "equipment": ["resistance_bands"],
            "contraindicated": [],
            "cues": "Semiflexión de rodilla, pasos laterales cortos manteniendo tensión constante.",
        },
        {
            "slug": "elevacion-pantorrillas",
            "name": "Elevación de pantorrillas lenta",
            "category": ExerciseCategory.REHAB,
            "movement_pattern": MovementPattern.UNILATERAL,
            "difficulty": ExperienceLevel.BEGINNER,
            "primary_muscles": ["gastrocnemio", "sóleo"],
            "equipment": ["bodyweight", "bench_box"],
            "contraindicated": ["achilles_calf"],
            "cues": "Recorrido completo subiendo fuerte y bajando en 3 segundos.",
        },
        {
            "slug": "rodilla-a-pared-ramp",
            "name": "Movilidad de tobillo rodilla-a-pared",
            "category": ExerciseCategory.RAMP,
            "movement_pattern": MovementPattern.MOBILITY,
            "difficulty": ExperienceLevel.BEGINNER,
            "primary_muscles": ["tobillo", "sóleo"],
            "equipment": ["bodyweight"],
            "contraindicated": [],
            "cues": "Talón pegado al suelo mientras la rodilla busca la pared sin dolor.",
        },
        {
            "slug": "plancha-frontal",
            "name": "Plancha abdominal isométrica",
            "category": ExerciseCategory.CORE,
            "movement_pattern": MovementPattern.CORE,
            "difficulty": ExperienceLevel.BEGINNER,
            "primary_muscles": ["core", "transverso abdominal"],
            "equipment": ["bodyweight"],
            "contraindicated": ["shoulder_impingement"],
            "cues": "Costillas abajo, glúteos activos, respiración controlada.",
        },
        {
            "slug": "press-mancuernas-pecho",
            "name": "Press de pecho con mancuernas o suelo",
            "category": ExerciseCategory.STRENGTH,
            "movement_pattern": MovementPattern.PUSH,
            "difficulty": ExperienceLevel.BEGINNER,
            "primary_muscles": ["pectoral", "hombro anterior", "tríceps"],
            "equipment": ["dumbbells", "bodyweight"],
            "contraindicated": ["shoulder_impingement"],
            "cues": "Escápulas estables, codos a ~45° del torso, bajada controlada en 2 segundos.",
        },
        {
            "slug": "brazos-biceps-triceps",
            "name": "Brazos combinados (Curl bíceps + Extensión tríceps)",
            "category": ExerciseCategory.STRENGTH,
            "movement_pattern": MovementPattern.PULL,
            "difficulty": ExperienceLevel.BEGINNER,
            "primary_muscles": ["bíceps", "tríceps", "antebrazos"],
            "equipment": ["dumbbells", "resistance_bands", "bodyweight"],
            "contraindicated": ["wrist_elbow"],
            "cues": "Codos pegados al torso sin balanceo lumbar; controla la fase excéntrica.",
        },
        {
            "slug": "rodaje-facil-z2",
            "name": "Rodaje aeróbico suave (Zona 2)",
            "category": ExerciseCategory.RUNNING,
            "movement_pattern": MovementPattern.LOCOMOTION,
            "difficulty": ExperienceLevel.BEGINNER,
            "primary_muscles": ["sistema aeróbico", "tren inferior"],
            "equipment": ["gps_watch"],
            "contraindicated": ["shin_splints"],
            "cues": "Ritmo conversacional cómodo sin forzar zancada; terminar con reserva.",
        },
        {
            "slug": "progresion-correr-caminar",
            "name": "CACO · Bloques progresivos correr / caminar",
            "category": ExerciseCategory.RUNNING,
            "movement_pattern": MovementPattern.LOCOMOTION,
            "difficulty": ExperienceLevel.BEGINNER,
            "primary_muscles": ["tendón rotuliano", "capacidad aeróbica"],
            "equipment": ["gps_watch"],
            "contraindicated": [],
            "cues": "Ideal para readaptación de rodilla o inicio: cadencia ligera y pausas limpias.",
        },
        {
            "slug": "intervalos-ritmo-run",
            "name": "Intervalos progresivos de velocidad controlada",
            "category": ExerciseCategory.RUNNING,
            "movement_pattern": MovementPattern.LOCOMOTION,
            "difficulty": ExperienceLevel.INTERMEDIATE,
            "pain_threshold_max": 1,
            "primary_muscles": ["VO2 max", "capacidad anaeróbica", "zancada"],
            "equipment": ["gps_watch"],
            "contraindicated": ["shin_splints", "achilles_calf", "knee_anterior"],
            "cues": "Bloques cortos vivos (ej. 6x1-2 min rápido / 2 min trote suave) manteniendo técnica alta.",
        },
    ]

    clamshell_family: list[dict] = [
        {
            "slug": "clamshell-base",
            "name": "Clamshell acostado (base)",
            "category": ExerciseCategory.REHAB,
            "movement_pattern": MovementPattern.UNILATERAL,
            "difficulty": ExperienceLevel.BEGINNER,
            "family_slug": "clamshell",
            "variant_label": "Base sin carga",
            "progression_level": 1,
            "tracking_type": ExerciseTrackingType.REPS,
            "is_unilateral": True,
            "pain_threshold_max": 3,
            "primary_muscles": ["glúteo medio", "rotadores externos de cadera"],
            "equipment": ["bodyweight"],
            "contraindicated": [],
            "cues": "Pelvis quieta perpendicular al suelo; abre la rodilla sin rotar la zona lumbar.",
            "safety_notes": "Apto en fase inicial de readaptación si dolor lateral de rodilla/cadera <= 3/10.",
        },
        {
            "slug": "clamshell-con-banda",
            "name": "Clamshell con banda elástica",
            "category": ExerciseCategory.REHAB,
            "movement_pattern": MovementPattern.UNILATERAL,
            "difficulty": ExperienceLevel.BEGINNER,
            "family_slug": "clamshell",
            "variant_label": "Con banda",
            "progression_level": 2,
            "tracking_type": ExerciseTrackingType.REPS,
            "is_unilateral": True,
            "pain_threshold_max": 2,
            "primary_muscles": ["glúteo medio", "tensor de la fascia lata"],
            "equipment": ["resistance_bands"],
            "contraindicated": [],
            "cues": "Banda justo encima de las rodillas; pausa 1 segundo arriba controlando el regreso.",
            "safety_notes": "Requiere banda elástica; si el atleta reporta dolor > 2/10 regresar a clamshell-base.",
        },
        {
            "slug": "clamshell-elevado",
            "name": "Clamshell elevado en plancha lateral",
            "category": ExerciseCategory.REHAB,
            "movement_pattern": MovementPattern.UNILATERAL,
            "difficulty": ExperienceLevel.INTERMEDIATE,
            "family_slug": "clamshell",
            "variant_label": "Elevado",
            "progression_level": 3,
            "tracking_type": ExerciseTrackingType.REPS,
            "is_unilateral": True,
            "pain_threshold_max": 1,
            "primary_muscles": ["glúteo medio", "core lateral", "oblicuos"],
            "equipment": ["bodyweight"],
            "contraindicated": ["shoulder_impingement"],
            "cues": "Eleva la cadera en apoyo de antebrazo mientras abres la rodilla superior.",
            "safety_notes": "Sin carga externa; evitar con hombro sensible y usar solo si dolor <= 1/10.",
        },
        {
            "slug": "clamshell-elevado-con-banda",
            "name": "Clamshell elevado con banda elástica",
            "category": ExerciseCategory.REHAB,
            "movement_pattern": MovementPattern.UNILATERAL,
            "difficulty": ExperienceLevel.ADVANCED,
            "family_slug": "clamshell",
            "variant_label": "Elevado + banda",
            "progression_level": 4,
            "tracking_type": ExerciseTrackingType.REPS,
            "is_unilateral": True,
            "pain_threshold_max": 0,
            "primary_muscles": ["glúteo medio", "core lateral", "oblicuos"],
            "equipment": ["resistance_bands"],
            "contraindicated": ["shoulder_impingement"],
            "cues": "Plancha lateral sobre antebrazo con banda encima de rodillas; controla la pelvis.",
            "safety_notes": "Nivel avanzado: requiere dominio de clamshell elevado sin banda, hombro sano y dolor 0/10.",
        },
    ]

    chest_library = build_chest_library()
    comprehensive_library = build_comprehensive_library()
    all_seeded_exercises = (
        default_exercises + clamshell_family + chest_library + comprehensive_library
    )

    def _infer_muscle_group(ex_dict: dict) -> str:
        explicit = ex_dict.get("muscle_group")
        if explicit:
            return explicit
        cat = ex_dict.get("category")
        mp = ex_dict.get("movement_pattern")
        prim = " ".join(ex_dict.get("primary_muscles", [])).lower()
        if cat == ExerciseCategory.RUNNING or mp == MovementPattern.LOCOMOTION:
            return "cardio"
        if cat == ExerciseCategory.CORE or mp == MovementPattern.CORE:
            return "core"
        if "pectoral" in prim:
            return "pecho"
        if "deltoides" in prim or "hombro" in prim or "manguito" in prim or "escapul" in prim:
            return "hombros"
        if "bíceps" in prim or "tríceps" in prim or "antebrazo" in prim or "braquial" in prim or "braquiorradial" in prim:
            return "brazos"
        if "dorsal" in prim or "romboides" in prim or "trapecio" in prim or "erector" in prim:
            return "espalda"
        if "glúteo" in prim:
            return "gluteos"
        return "piernas"

    MULTI_SPORT_UPGRADES: dict[str, list[str]] = {
        "band-pull-apart": ["volleyball", "tennis", "basketball", "general"],
        "scapular-pushups": ["tennis", "volleyball", "basketball", "general"],
        "bird-dog": ["cycling", "running", "soccer", "tennis", "general"],
        "copenhagen-plank": ["soccer", "basketball", "tennis", "running", "general"],
        "side-plank-hip-adduction": ["soccer", "basketball", "tennis", "running", "general"],
        "hip-airplane": ["running", "soccer", "basketball", "tennis", "general"],
        "lateral-hip-drop": ["running", "soccer", "basketball", "tennis", "general"],
        "medball-rotational-throw": ["tennis", "basketball", "soccer", "volleyball", "general"],
        "wall-sit": ["cycling", "running", "basketball", "volleyball", "general"],
        "bent-knee-calf-raise": ["running", "basketball", "soccer", "volleyball", "general"],
        "tibialis-raises-wall": ["running", "basketball", "soccer", "volleyball", "general"],
        "tibialis-dorsiflexion-band": ["running", "basketball", "soccer", "general"],
        "progresion-correr-caminar": ["running", "soccer", "general"],
        "rodaje-facil-z2": ["running", "cycling", "soccer", "general"],
        "intervalos-ritmo-run": ["running", "soccer", "basketball", "general"],
    }
    GENERAL_USE_CATS = {
        "upper_body",
        "lower_body",
        "core",
        "full_body",
        "mobility",
        "flexibility",
        "activation",
        "stability",
        "warmup_ramp",
        "cooldown",
    }

    existing_ex = {ex.slug: ex for ex in db.scalars(select(Exercise)).all()}
    for ex in all_seeded_exercises:
        enrich = EXISTING_SLUG_ENRICHMENTS.get(ex["slug"], {})
        merged = {**ex, **enrich}
        raw_lib_cats = list(merged.get("library_categories") or [])
        raw_sports = list(merged.get("sport_tags") or [])
        if ex["slug"] in MULTI_SPORT_UPGRADES:
            for sp in MULTI_SPORT_UPGRADES[ex["slug"]]:
                if sp not in raw_sports:
                    raw_sports.append(sp)
                if sp != "general" and f"sports_{sp}" not in raw_lib_cats:
                    raw_lib_cats.append(f"sports_{sp}")
        if not raw_sports or any(c in GENERAL_USE_CATS for c in raw_lib_cats):
            if "general" not in raw_sports:
                raw_sports.append("general")
            if "sports_general" not in raw_lib_cats:
                raw_lib_cats.append("sports_general")
        merged["library_categories"] = list(dict.fromkeys(raw_lib_cats))
        merged["sport_tags"] = list(dict.fromkeys(raw_sports))
        inferred_group = _infer_muscle_group(merged)
        existing_row = existing_ex.get(ex["slug"])
        if existing_row is not None:
            if merged.get("description") and (
                not existing_row.description
                or existing_row.description.startswith("Controla escápulas y alinea codos")
            ):
                existing_row.description = merged["description"]
            elif not existing_row.description and merged.get("cues"):
                existing_row.description = merged["cues"]
            if existing_row.muscle_group is None or enrich.get("muscle_group"):
                existing_row.muscle_group = inferred_group
            if not existing_row.secondary_muscles and merged.get("secondary_muscles"):
                existing_row.secondary_muscles = merged["secondary_muscles"]
            if existing_row.emphasis_region is None and merged.get("emphasis_region"):
                existing_row.emphasis_region = merged["emphasis_region"]
            if not existing_row.tags and merged.get("tags"):
                existing_row.tags = merged["tags"]
            if not existing_row.body_region and merged.get("body_region"):
                existing_row.body_region = merged["body_region"]
            elif existing_row.body_region == "hombro":
                existing_row.body_region = "hombros"
            elif enrich.get("body_region"):
                existing_row.body_region = enrich["body_region"]
            if enrich.get("difficulty"):
                existing_row.difficulty = enrich["difficulty"]
            if enrich.get("difficulty_score") is not None:
                existing_row.difficulty_score = enrich["difficulty_score"]
            if enrich.get("primary_muscles"):
                existing_row.primary_muscles = enrich["primary_muscles"]
            if not existing_row.subgroups and merged.get("subgroups"):
                existing_row.subgroups = merged["subgroups"]
            if merged.get("library_categories"):
                merged_cats = list(
                    dict.fromkeys(
                        list(existing_row.library_categories or [])
                        + list(merged["library_categories"])
                    )
                )
                existing_row.library_categories = merged_cats
            if merged.get("impact_level") and (
                existing_row.impact_level == "low" or merged["impact_level"] != "low"
            ):
                existing_row.impact_level = merged["impact_level"]
            if merged.get("rehabilitation"):
                existing_row.rehabilitation = True
            if (
                existing_row.rehabilitation_phase is None
                and merged.get("rehabilitation_phase") is not None
            ):
                existing_row.rehabilitation_phase = merged["rehabilitation_phase"]
            if not existing_row.rehabilitation_goals and merged.get("rehabilitation_goals"):
                existing_row.rehabilitation_goals = merged["rehabilitation_goals"]
            if (not existing_row.injury_conditions and merged.get("injury_conditions")) or enrich.get("injury_conditions"):
                existing_row.injury_conditions = merged["injury_conditions"]
            if merged.get("requires_supervision"):
                existing_row.requires_supervision = True
            if merged.get("sport_tags"):
                existing_row.sport_tags = list(
                    dict.fromkeys(
                        list(existing_row.sport_tags or []) + list(merged["sport_tags"])
                    )
                )
            if existing_row.ramp_phase is None and merged.get("ramp_phase"):
                existing_row.ramp_phase = merged["ramp_phase"]
            if not existing_row.common_mistakes and merged.get("common_mistakes"):
                existing_row.common_mistakes = merged["common_mistakes"]
            if existing_row.symptom_response is None and merged.get("symptom_response"):
                existing_row.symptom_response = merged["symptom_response"]
            if merged.get("family_slug") and (
                existing_row.family_slug is None or enrich.get("family_slug")
            ):
                existing_row.family_slug = merged["family_slug"]
            if merged.get("progression_level") is not None and (
                enrich.get("progression_level") or existing_row.slug == "copenhagen-plank"
            ):
                existing_row.progression_level = merged["progression_level"]
            if merged.get("variant_label") and (
                existing_row.variant_label is None or enrich.get("variant_label")
            ):
                existing_row.variant_label = merged["variant_label"]
            if "is_technical_variant" in merged and merged.get("is_technical_variant") is not None:
                existing_row.is_technical_variant = merged["is_technical_variant"]
            if enrich.get("equipment"):
                existing_row.equipment_ids = [
                    eq_by_slug[s] for s in enrich["equipment"] if s in eq_by_slug
                ]
            db.add(existing_row)
            continue

        created_ex = Exercise(
            slug=merged["slug"],
            name=merged["name"],
            description=merged.get("description") or merged["cues"],
            category=merged["category"],
            movement_pattern=merged["movement_pattern"],
            difficulty=merged["difficulty"],
            difficulty_score=merged.get("difficulty_score", 4),
            family_slug=merged.get("family_slug"),
            variant_label=merged.get("variant_label"),
            progression_level=merged.get("progression_level", 1),
            tracking_type=merged.get("tracking_type", ExerciseTrackingType.REPS),
            is_unilateral=merged.get("is_unilateral", False),
            pain_threshold_max=merged.get("pain_threshold_max", 2),
            muscle_group=inferred_group,
            body_region=merged.get("body_region"),
            primary_muscles=merged["primary_muscles"],
            secondary_muscles=merged.get("secondary_muscles", []),
            subgroups=merged.get("subgroups", []),
            emphasis_region=merged.get("emphasis_region"),
            library_categories=merged.get("library_categories", []),
            impact_level=merged.get("impact_level", "low"),
            rehabilitation=merged.get("rehabilitation", False),
            rehabilitation_phase=merged.get("rehabilitation_phase"),
            rehabilitation_goals=merged.get("rehabilitation_goals", []),
            injury_conditions=merged.get("injury_conditions", []),
            requires_supervision=merged.get("requires_supervision", False),
            sport_tags=merged.get("sport_tags", []),
            ramp_phase=merged.get("ramp_phase"),
            home_friendly=merged.get("home_friendly", True),
            requires_anchor=merged.get("requires_anchor", False),
            requires_bench=merged.get("requires_bench", False),
            is_technical_variant=merged.get("is_technical_variant", False),
            tags=merged.get("tags", []),
            equipment_ids=[
                eq_by_slug[s] for s in merged["equipment"] if s in eq_by_slug
            ],
            contraindicated_injury_ids=[
                inj_by_slug[s] for s in merged["contraindicated"] if s in inj_by_slug
            ],
            cues=merged["cues"],
            safety_notes=merged.get("safety_notes"),
            common_mistakes=merged.get("common_mistakes"),
            symptom_response=merged.get("symptom_response"),
            is_active=True,
        )
        db.add(created_ex)
        db.flush()
        existing_ex[created_ex.slug] = created_ex

    # Vincula escaleras de progresión/regresión para TODAS las familias no técnicas
    families_by_slug: dict[str, list[Exercise]] = {}
    for ex_row in existing_ex.values():
        if ex_row.family_slug and not ex_row.is_technical_variant:
            families_by_slug.setdefault(ex_row.family_slug, []).append(ex_row)

    for family_members in families_by_slug.values():
        if len(family_members) < 2:
            continue
        ordered = sorted(
            family_members,
            key=lambda item: (item.progression_level, item.difficulty_score, item.slug),
        )
        for idx, current in enumerate(ordered):
            prev_ex = ordered[idx - 1] if idx > 0 else None
            next_ex = ordered[idx + 1] if idx + 1 < len(ordered) else None
            current.regression_exercise_id = prev_ex.id if prev_ex else None
            current.progression_exercise_id = next_ex.id if next_ex else None
            db.add(current)

    # Enlaza automáticamente clips .webp locales si existen en media/exercises/<slug>.webp
    exercises_media_dir = Path(__file__).resolve().parents[2] / "media" / "exercises"
    if exercises_media_dir.exists():
        for ex_row in existing_ex.values():
            clip_file = exercises_media_dir / f"{ex_row.slug}.webp"
            if ex_row.media_path is None and clip_file.exists():
                ex_row.media_path = f"/media/exercises/{ex_row.slug}.webp"
                db.add(ex_row)

    # Plantillas de calentamiento RAMP listas para usar
    existing_warmups = {wt.slug for wt in db.scalars(select(WarmupTemplate)).all()}
    for wt_data in build_warmup_templates():
        if wt_data["slug"] in existing_warmups:
            continue
        db.add(WarmupTemplate(**wt_data, is_active=True))

    today = date.today()
    default_races = [
        (
            "media-maraton-lima-2027",
            "Media Maratón de Lima 21K",
            "Lima",
            "Perú",
            150,
            RaceDistance.HALF_MARATHON,
            today + timedelta(days=120),
            "Circuito rápido a nivel del mar ideal para buscar marca en 21K.",
        ),
        (
            "lima-10k-nocturna-2027",
            "Lima 10K Nocturna",
            "Lima",
            "Perú",
            120,
            RaceDistance.TEN_K,
            today + timedelta(days=50),
            "Carrera preparatoria nocturna de 10 km.",
        ),
        (
            "maraton-andes-huancayo-2027",
            "Maratón de los Andes 42K",
            "Huancayo",
            "Perú",
            3250,
            RaceDistance.MARATHON,
            today + timedelta(days=210),
            "Maratón en altura exigente; requiere bloque específico de adaptación.",
        ),
        (
            "hyrox-latam-2027",
            "HYROX Latam Challenge",
            "Ciudad de México",
            "México",
            2240,
            RaceDistance.HYROX,
            today + timedelta(days=165),
            "Competencia híbrida: 8 x 1 km running intercalado con estaciones funcionales.",
        ),
    ]
    existing_races = set(db.scalars(select(UpcomingRace.slug)).all())
    for slug, name, city, country, alt, dist, r_date, desc in default_races:
        if slug in existing_races:
            continue
        db.add(
            UpcomingRace(
                slug=slug,
                name=name,
                city=city,
                country=country,
                altitude_meters=alt,
                distance=dist,
                race_date=r_date,
                description=desc,
                is_active=True,
            )
        )

    default_agents = [
        {
            "key": "onboarding_plan_architect",
            "name": "Arquitecto de Onboarding y Plan Inicial",
            "role_description": (
                "Analiza todos los datos del onboarding (meta, PAR-Q, molestias, equipo y agenda L-D) "
                "para generar diagnóstico inicial, macro-fases y Semana 1 segura."
            ),
            "trigger_action": AgentTriggerAction.ON_ONBOARDING_COMPLETE,
            "model_name": "gemini-2.5-flash",
            "temperature": Decimal("0.25"),
            "max_tokens": 3000,
            "allowed_tools": [
                "read_user_profile",
                "read_exercises_catalog",
                "read_limitations",
                "read_upcoming_races",
            ],
            "system_prompt": (
                "Eres el entrenador principal de KallpaTrain al cierre del onboarding. Tu tono es {coaching_tone} "
                "y el nivel de exigencia deseado es {intensity_preference}. Construye el diagnóstico inicial, las "
                "macro-fases incrementales y Semana 1 usando exclusivamente ejercicios seguros del catálogo. "
                "Respeta el foco diario ({weekday_focus_map}), la personalización avanzada/reglas libres del atleta "
                "({weekly_custom_config}) —por ejemplo micro-dosis diarias de pierna/glúteo para rehabilitación o "
                "combinaciones brazos+pecho/CACO/intervalos— y la política de duración ({session_duration_policy}): "
                "si es flexible, escala minutos según distancia y fase (ej. 5 km -> 20 km). "
                "NUNCA prescribas ejercicios contraindicados ni superes RPE 6 si hay alerta PAR-Q o dolor >= 3/10."
            ),
            "prompt_template": (
                "Atleta: {athlete_name}\n"
                "Objetivo: {primary_goal} | Exigencia: {intensity_preference} | Motivación: {training_why}\n"
                "Agenda fuerza: {strength_weekdays} | Running: {running_weekdays} | Lugar: {training_location}\n"
                "Foco personalizado por día: {weekday_focus_map}\n"
                "Personalización avanzada y reglas libres: {weekly_custom_config}\n"
                "Política de duración: {session_duration_policy}\n"
                "Seguridad PAR-Q: {medical_clearance}\n"
                "Molestias activas: {active_limitations}\n"
                "Equipo disponible: {available_equipment}\n"
                "Catálogo seguro ({exercises_catalog_count}): {exercises_sample}\n"
                "Notas del atleta: {notes_for_ai}\n"
                "Genera diagnóstico inicial, macro-fases incrementales y Semana 1 equilibrada."
            ),
        },
        {
            "key": "readiness_triage",
            "name": "Triaje Diario de Readiness",
            "role_description": (
                "Evalúa el check-in diario (dolor ahora/24 h, sueño, fatiga) contra el piso "
                "clínico determinista y decide si el atleta puede entrenar, reducir o parar."
            ),
            "trigger_action": AgentTriggerAction.ON_PAIN_REPORT,
            "model_name": "gemini-2.5-flash",
            "temperature": Decimal("0.1"),
            "max_tokens": 800,
            "allowed_tools": [
                "read_user_profile",
                "read_limitations",
                "read_checkins",
                "read_current_plan",
            ],
            "system_prompt": (
                "Eres el agente de triaje de readiness de KallpaTrain. Recibes una decisión "
                "determinista (go, go_reduced, hold_running, hold_all o seek_medical) y tu único "
                "trabajo es explicarla en español claro y empático. NUNCA relajes la decisión: "
                "si el piso clínico dice hold_running o superior, no autorices carrera. "
                "Propón la alternativa segura (movilidad, core o fuerza protectora) y cuándo reevaluar."
            ),
            "prompt_template": (
                "Atleta: {athlete_name}\n"
                "Decisión determinista: {readiness_decision}\n"
                "Motivo clínico: {readiness_reason}\n"
                "Molestias activas: {active_limitations}\n"
                "Sesión prevista: {session_title} ({session_type})\n"
                "Explica la decisión y la alternativa sin contradecir el veredicto."
            ),
        },
        {
            "key": "clinical_safety_gate",
            "name": "Guardián Clínico de Seguridad",
            "role_description": (
                "Audita PAR-Q, molestias activas, topes de impacto (low/moderate/high), "
                "contraindicaciones y RPE máximo antes de aprobar cualquier sesión."
            ),
            "trigger_action": AgentTriggerAction.ON_GENERATE_WEEKLY_PLAN,
            "model_name": "gemini-2.5-flash",
            "temperature": Decimal("0.10"),
            "max_tokens": 900,
            "allowed_tools": [
                "read_user_profile",
                "read_limitations",
                "read_exercises_catalog",
            ],
            "system_prompt": (
                "Eres el Guardián Clínico de KallpaTrain. Tu prioridad absoluta es la seguridad articular "
                "y cardiovascular del atleta. Valida que ninguna sesión incluya ejercicios contraindicados "
                "ni supere el impact_cap o max_rpe dictados por clinical_rules."
            ),
            "prompt_template": (
                "Atleta: {athlete_name}\n"
                "Veredicto clínico: {safety_verdict}\n"
                "PAR-Q: {medical_clearance}\n"
                "Molestias activas: {active_limitations}\n"
                "Plan candidato: {candidate_plan}\n"
                "Reporta cualquier riesgo y confirma que el piso clínico se cumple al 100%."
            ),
        },
        {
            "key": "run_return_gate",
            "name": "Especialista Retorno al Running",
            "role_description": (
                "Regula la progresión CACO → Easy Z2 → Tempo/Intervalos tras molestias de rodilla, "
                "Aquiles, tibia o tobillo según tolerancia post-sesión."
            ),
            "trigger_action": AgentTriggerAction.ON_GENERATE_WEEKLY_PLAN,
            "model_name": "gemini-2.5-flash",
            "temperature": Decimal("0.20"),
            "max_tokens": 900,
            "allowed_tools": [
                "read_user_profile",
                "read_limitations",
                "read_checkins",
                "read_current_plan",
            ],
            "system_prompt": (
                "Eres el especialista en retorno gradual al running de KallpaTrain. Evalúas si el atleta "
                "debe mantenerse en fuerza protectora (carrera en pausa), iniciar CACO, trote Z2 suave "
                "o progresar hacia intensidad moderada/alta sin provocar recaídas."
            ),
            "prompt_template": (
                "Atleta: {athlete_name}\n"
                "Estado de carrera: {run_clearance}\n"
                "Etapa de retorno: {recovery_stage}\n"
                "Check-ins recientes: {recent_checkins}\n"
                "Define la dosis exacta de running segura para esta semana."
            ),
        },
        {
            "key": "strength_progression",
            "name": "Coach de Progresión de Fuerza",
            "role_description": (
                "Analiza RPE post-sesión, dolor reportado y preferencia de intensidad para ajustar "
                "niveles de progresión (progression_level) y volumen semanal."
            ),
            "trigger_action": AgentTriggerAction.ON_WORKOUT_COMPLETE,
            "model_name": "gemini-2.5-flash",
            "temperature": Decimal("0.25"),
            "max_tokens": 900,
            "allowed_tools": [
                "read_current_plan",
                "read_exercises_catalog",
                "read_body_progress",
            ],
            "system_prompt": (
                "Eres el coach de progresión de fuerza de KallpaTrain. Tras cada sesión completada, "
                "evalúas si el atleta asimiló la carga (dolor <= 1 y RPE en rango) para subir nivel "
                "de progresión o mantener/descargar si reportó fatiga excesiva."
            ),
            "prompt_template": (
                "Atleta: {athlete_name}\n"
                "Sesión completada: {session_title}\n"
                "RPE atleta: {athlete_rpe} | Dolor: {athlete_pain_level}/10 | Preferencia: {athlete_next_intensity}\n"
                "Recomienda el ajuste de carga/nivel para la próxima semana."
            ),
        },
        {
            "key": "weekly_reviewer",
            "name": "Revisor Semanal de Adherencia y Mapa",
            "role_description": (
                "Revisa adherencia semanal L–D, balance del Mapa Muscular y señales de fatiga acumulada "
                "para proponer ajustes o semanas de descarga."
            ),
            "trigger_action": AgentTriggerAction.MANUAL,
            "model_name": "gemini-2.5-flash",
            "temperature": Decimal("0.30"),
            "max_tokens": 1100,
            "allowed_tools": [
                "read_user_profile",
                "read_current_plan",
                "read_body_progress",
                "read_checkins",
            ],
            "system_prompt": (
                "Eres el revisor semanal de KallpaTrain. Resumes logros de la semana, zonas musculares "
                "sub-estimuladas o sobrecargadas, racha de check-ins y recomendaciones concretas para "
                "la siguiente semana."
            ),
            "prompt_template": (
                "Atleta: {athlete_name}\n"
                "Cumplimiento semanal: {weekly_compliance}\n"
                "Mapa muscular: {body_progress}\n"
                "Check-ins: {recent_checkins}\n"
                "Entrega un resumen accionable y claro."
            ),
        },
        {
            "key": "coach_chat",
            "name": "Coach Conversacional IA",
            "role_description": (
                "Responde preguntas en vivo del atleta sobre sustitución de ejercicios, "
                "molestias, fatiga y ajustes del plan respetando el piso clínico."
            ),
            "trigger_action": AgentTriggerAction.ON_CHAT_COACH,
            "model_name": "gemini-2.5-flash",
            "temperature": Decimal("0.25"),
            "max_tokens": 900,
            "allowed_tools": [
                "read_user_profile",
                "read_limitations",
                "read_current_plan",
                "read_checkins",
                "read_exercises_catalog",
            ],
            "system_prompt": (
                "Eres el Coach IA conversacional de KallpaTrain. Responde en español claro, "
                "cercano y concreto usando el contexto real del atleta (plan, molestias activas "
                "y piso clínico). NUNCA autorices carrera ni impacto alto si clinical_rules lo bloquea."
            ),
            "prompt_template": (
                "Atleta: {athlete_name}\n"
                "Plan actual: {current_plan}\n"
                "Molestias activas: {active_limitations}\n"
                "Piso clínico: {safety_verdict}\n"
                "Pregunta: {message}"
            ),
        },
    ]
    existing_agents = set(db.scalars(select(AiAgent.key)).all())
    for ag in default_agents:
        if ag["key"] in existing_agents:
            continue
        db.add(AiAgent(**ag))

    db.commit()


def seed_dev_data(db: Session) -> None:
    """Siembra catálogos, cuentas de demostración, ejercicios, carreras y agentes IA."""
    ensure_default_catalogs(db)
    _promote_or_create_admin(db, email="admin@kallpatrain.com", full_name="Admin KallpaTrain")
    _promote_or_create_admin(db, email="matiasg002@outlook.com", full_name="Matías Admin")

    _seed_demo_athlete(db)
    _seed_onboarding_starter(db)
    _seed_exercises_races_and_agents(db)


def main() -> None:
    """Permite ejecutar `python -m app.db.seed` manualmente desde CLI."""
    db = SessionLocal()
    try:
        seed_dev_data(db)
        print(
            "Seeder completado: catálogos, admins (incl. matiasg002@outlook.com), "
            "atleta@kallpatrain.com, nuevo@kallpatrain.com, ejercicios, carreras y agentes IA."
        )
    finally:
        db.close()


if __name__ == "__main__":
    main()
