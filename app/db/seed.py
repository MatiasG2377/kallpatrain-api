"""Seeder idempotente para catálogos base y datos completos de desarrollo."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.ai_agent import AgentTriggerAction, AiAgent
from app.models.athlete_metric import AthleteMetric, MetricSource, MetricType
from app.models.equipment import Equipment, EquipmentCategory, UserEquipment
from app.models.exercise import Exercise, ExerciseCategory, MovementPattern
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
    ("barbell_rack", "Barra y discos / Rack", EquipmentCategory.STRENGTH),
    ("kettlebell", "Kettlebell / Pesa rusa", EquipmentCategory.STRENGTH),
    ("pullup_bar", "Barra de dominadas", EquipmentCategory.STRENGTH),
    ("bench_box", "Banco o cajón / Escalón", EquipmentCategory.STRENGTH),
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
            "name": "Bloques progresivos correr / caminar",
            "category": ExerciseCategory.RUNNING,
            "movement_pattern": MovementPattern.LOCOMOTION,
            "difficulty": ExperienceLevel.BEGINNER,
            "primary_muscles": ["tendón rotuliano", "capacidad aeróbica"],
            "equipment": ["gps_watch"],
            "contraindicated": [],
            "cues": "Ideal para readaptación de rodilla o inicio: cadencia ligera y pausas limpias.",
        },
    ]

    existing_ex = set(db.scalars(select(Exercise.slug)).all())
    for ex in default_exercises:
        if ex["slug"] in existing_ex:
            continue
        db.add(
            Exercise(
                slug=ex["slug"],
                name=ex["name"],
                description=ex["cues"],
                category=ex["category"],
                movement_pattern=ex["movement_pattern"],
                difficulty=ex["difficulty"],
                primary_muscles=ex["primary_muscles"],
                equipment_ids=[
                    eq_by_slug[s] for s in ex["equipment"] if s in eq_by_slug
                ],
                contraindicated_injury_ids=[
                    inj_by_slug[s] for s in ex["contraindicated"] if s in inj_by_slug
                ],
                cues=ex["cues"],
                is_active=True,
            )
        )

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
            "key": "weekly_plan_architect",
            "name": "Arquitecto de Plan Híbrido",
            "role_description": "Diseña microciclos semanales combinando fuerza, running y readaptación según agenda L-D y equipo.",
            "trigger_action": AgentTriggerAction.ON_GENERATE_WEEKLY_PLAN,
            "model_name": "gemini-2.5-flash",
            "temperature": Decimal("0.25"),
            "max_tokens": 3000,
            "allowed_tools": ["read_user_profile", "read_exercises_catalog", "read_limitations"],
            "system_prompt": (
                "Eres el entrenador principal de KallpaTrain. Tu tono debe ser {coaching_tone}. "
                "NUNCA prescribas ejercicios contraindicados para las lesiones activas del atleta ni "
                "superes la duración de sesión configurada. Si medical_clearance indica alerta, "
                "limita la intensidad a RPE 6-7 y recuerda autorización médica."
            ),
            "prompt_template": (
                "Atleta: {athlete_name}\n"
                "Objetivo: {primary_goal} | Motivación: {training_why}\n"
                "Agenda fuerza: {strength_weekdays} | Running: {running_weekdays}\n"
                "Seguridad PAR-Q: {medical_clearance}\n"
                "Molestias activas: {active_limitations}\n"
                "Equipo disponible: {available_equipment}\n"
                "Catálogo activo ({exercises_catalog_count}): {exercises_sample}\n"
                "Notas: {notes_for_ai}\n"
                "Genera un microciclo equilibrado respetando las reglas de recuperación 24h."
            ),
        },
        {
            "key": "rehab_safety_guard",
            "name": "Guardián de Seguridad y Readaptación",
            "role_description": "Evalúa reportes de dolor 0-10 / regla 24h y ajusta cargas o bloquea ejercicios riesgosos.",
            "trigger_action": AgentTriggerAction.ON_PAIN_REPORT,
            "model_name": "gemini-2.5-flash",
            "temperature": Decimal("0.15"),
            "max_tokens": 1500,
            "allowed_tools": ["read_limitations", "read_exercises_catalog", "flag_safety_deload"],
            "system_prompt": (
                "Eres el especialista conservador de readaptación de KallpaTrain. Prioridad absoluta: "
                "proteger articulaciones y aplicar regla de dolor 0-2/10 aceptable, >=3/10 reducir carga."
            ),
            "prompt_template": (
                "Revisa el estado de {athlete_name}.\n"
                "PAR-Q: {medical_clearance}\n"
                "Limitaciones activas: {active_limitations}\n"
                "Sugiere sustituciones seguras del catálogo y criterios claros de detención."
            ),
        },
        {
            "key": "onboarding_profiler",
            "name": "Perfilador de Onboarding",
            "role_description": "Traduce notas libres del atleta y bienvenida inicial sin fricción.",
            "trigger_action": AgentTriggerAction.ON_ONBOARDING_COMPLETE,
            "model_name": "gemini-2.5-flash",
            "temperature": Decimal("0.40"),
            "max_tokens": 1200,
            "allowed_tools": ["read_user_profile", "read_upcoming_races"],
            "system_prompt": (
                "Resume el punto de partida del atleta con tono {coaching_tone}, resaltando fortalezas, "
                "cuidados articulares y primer hito realista."
            ),
            "prompt_template": (
                "Da la bienvenida a {athlete_name} considerando su meta {primary_goal}, "
                "motivación '{training_why}' y notas '{notes_for_ai}'."
            ),
        },
        {
            "key": "workout_feedback_coach",
            "name": "Coach de Feedback Post-Sesión",
            "role_description": "Analiza RPE, sensaciones post-entrenamiento y evolución longitudinal.",
            "trigger_action": AgentTriggerAction.ON_WORKOUT_COMPLETE,
            "model_name": "gemini-2.5-flash",
            "temperature": Decimal("0.35"),
            "max_tokens": 1200,
            "allowed_tools": ["read_user_profile", "read_evolution_metrics"],
            "system_prompt": (
                "Responde en español claro con tono {coaching_tone}. Valida fatiga, sueño y molestias "
                "antes de sugerir progresión de carga."
            ),
            "prompt_template": (
                "Evalúa la sesión completada por {athlete_name}. Limitaciones activas: {active_limitations}. "
                "Indica si conviene progresar, mantener o descargar."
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
