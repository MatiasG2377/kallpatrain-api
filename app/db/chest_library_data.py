"""Biblioteca completa de 105 ejercicios home-friendly de Pecho con escaleras de progresión unificadas."""

from app.models.exercise import ExerciseCategory, ExerciseTrackingType, MovementPattern
from app.models.user_profile import ExperienceLevel


def _slug(name: str) -> str:
    clean = (
        name.lower()
        .replace("½", "half")
        .replace("/", " ")
        .replace("(", "")
        .replace(")", "")
        .replace("ó", "o")
        .replace("í", "i")
        .replace("á", "a")
        .replace("é", "e")
        .replace("ú", "u")
    )
    tokens = ["".join(ch for ch in part if ch.isalnum()) for part in clean.split()]
    return "chest-" + "-".join(t for t in tokens if t)[:70]


def _chest_how_to(
    name: str,
    family_slug: str,
    emphasis_region: str,
    equipment: list[str],
    is_unilateral: bool,
) -> str:
    low = name.lower()
    if "knee push-up" in low or "one arm knee" in low:
        base = "Apoya las rodillas en colchoneta con torso recto desde rodillas a hombros, baja el pecho controlando 2 s hasta cerca del suelo y empuja firme."
    elif "incline" in low and "push-up" in low:
        base = "Apoya las manos sobre un banco, silla o escalón firme con cuerpo alineado, baja el pecho hacia el borde y empuja extendiendo brazos."
    elif "decline" in low and "push-up" in low or "feet elevated" in low:
        base = "Coloca los pies elevados en banco o cajón y las manos en el suelo; mantén abdomen duro, baja el pecho hacia el piso y empuja hacia arriba."
    elif "hand release" in low:
        base = "Desde plancha baja el pecho hasta apoyar suavemente el suelo, despega las manos 1 cm activando escápulas y vuelve a apoyar para empujar arriba."
    elif "diamond" in low:
        base = "Junta pulgares e índices formando un diamante bajo el esternón, mantén codos cerca del torso y baja lento antes de extender por completo."
    elif "close grip" in low and "push-up" in low:
        base = "Coloca las manos al ancho exacto de hombros, pega los codos a las costillas durante la bajada y empuja fuerte activando tríceps y pecho interno."
    elif "wide" in low and "push-up" in low:
        base = "Separa las manos más allá del ancho de hombros con dedos ligeramente hacia afuera, desciende el pecho controlado y sube sin bloquear bruscamente."
    elif "archer" in low or "typewriter" in low or "uneven" in low or "staggered" in low or "one arm" in low:
        base = "En posición de plancha distribuye la carga hacia un brazo mientras el brazo opuesto asiste extendido o escalonado; empuja manteniendo cadera nivelada."
    elif "hindu" in low or "dive bomber" in low:
        base = "Empieza en V invertida con cadera alta, desliza pecho rasante hacia adelante arqueando suave para subir y regresa por la misma trayectoria o invirtiendo."
    elif "explosive" in low or "clap" in low or "plyometric" in low:
        base = "Desde flexión controlada baja el pecho y empuja con máxima velocidad para despegar las manos del suelo, aterrizando con codos suaves amortiguando."
    elif "deficit" in low and "push-up" in low:
        base = "Apoya las manos sobre bloques, libros gruesos o paralelas bajas para aumentar el recorrido; desciende por debajo del plano de las manos y empuja."
    elif "lean" in low or "pseudo planche" in low:
        base = "Rota los dedos ligeramente hacia los lados, inclina los hombros por delante de las muñecas y baja lento manteniendo el cuerpo en línea."
    elif "push-up" in low or "push-up hold" in low:
        base = "Coloca manos al ancho de hombros en plancha estable, baja el pecho de forma controlada manteniendo codos a ~45° y empuja extendiendo brazos."
    elif "floor press" in low:
        base = "Acostado boca arriba con rodillas dobladas y pies en el suelo, baja los codos hasta que toquen suave el piso 1 s y empuja arriba."
    elif "pullover" in low:
        base = "Acostado en banco o suelo, sostén la carga arriba con codos casi rectos, llévala atrás sobre la cabeza estirando pecho y dorsal y regresa al frente."
    elif "fly" in low or "around the world" in low or "crossover" in low:
        base = "Con ligera flexión fija de codos abre los brazos en arco amplio sintiendo estiramiento en el pecho y junta las manos al centro apretando."
    elif "squeeze" in low or "hex press" in low or "crush press" in low:
        base = "Presiona las mancuernas o discos entre sí con fuerza constante al centro del pecho mientras empujas y bajas manteniendo la tensión interna."
    elif "bench press" in low or "spoto" in low or "larsen" in low or "board" in low or "pin press" in low or "guillotine" in low:
        base = "Acostado sobre el banco con escápulas retraídas y pies firmes, baja la carga controlada hacia la línea media del pecho y empuja sin perder estabilidad."
    elif "band" in low and "press" in low:
        base = "Sujeta la banda anclada atrás o pasando por la espalda alta, alinea antebrazos y empuja hacia el frente extendiendo brazos sin encoger hombros."
    elif "ring" in low or "suspension" in low:
        base = "Sujeta firme las anillas o cintas suspendidas con abdomen activado, baja el pecho controlando que las manos no se abran de golpe y junta arriba."
    elif "medicine ball" in low or "plate" in low or "landmine" in low:
        base = "Sostén el implemento con firmeza frente al pecho, estabiliza torso y core y empuja hacia adelante o arriba controlando la vuelta."
    else:
        base = f"Ejecuta {name.split('/')[0].strip()} con escápulas estables, control de descenso en 2 s y empuje limpio sin dolor articular."

    extra: list[str] = []
    if "resistance_bands" in equipment and "banda" not in base.lower():
        extra.append("Usa banda elástica para añadir resistencia progresiva al empuje.")
    if "weighted_backpack" in equipment or "weighted_vest" in equipment:
        extra.append("Usa chaleco o mochila bien ajustada sobre la espalda alta.")
    if is_unilateral and "un brazo" not in base.lower() and "unilateral" not in base.lower():
        extra.append("Trabaja un lado a la vez evitando rotar el tronco.")
    if emphasis_region == "clavicular" and "superior" not in base.lower() and "pies elevados" not in base.lower():
        extra.append("Enfatiza la porción clavicular (pecho superior).")
    return " ".join([base, *extra]).strip()


def _chest_item(
    name: str,
    *,
    difficulty: ExperienceLevel,
    difficulty_score: int,
    equipment: list[str],
    emphasis_region: str = "esternocostal",
    family_slug: str = "chest-home",
    progression_level: int = 1,
    is_unilateral: bool = False,
    requires_anchor: bool = False,
    requires_bench: bool = False,
    requires_supervision: bool = False,
    is_technical_variant: bool = False,
    impact_level: str = "low",
    tracking_type: ExerciseTrackingType = ExerciseTrackingType.REPS,
    contraindicated: list[str] | None = None,
    pain_threshold_max: int = 2,
    extra_tags: list[str] | None = None,
    cues: str | None = None,
    common_mistakes: str | None = None,
    symptom_response: str | None = None,
    safety_notes: str | None = None,
) -> dict:
    tags = ["chest", "home", *equipment]
    tags.append("unilateral" if is_unilateral else "bilateral")
    if is_technical_variant:
        tags.append("technical_variant")
    if extra_tags:
        for t in extra_tags:
            if t not in tags:
                tags.append(t)

    low_name = name.lower()
    sport_tags = ["general"]
    lib_cats = ["upper_body", "sports_general"]
    if any(
        kw in low_name
        for kw in ("explosive", "clap", "plyometric", "medicine ball", "landmine", "rotation")
    ):
        sport_tags.extend(["basketball", "tennis", "volleyball", "soccer"])
        lib_cats.extend(["sports_basketball", "sports_tennis", "sports_volleyball"])

    return {
        "slug": _slug(name),
        "name": name,
        "description": _chest_how_to(
            name,
            family_slug,
            emphasis_region,
            equipment,
            is_unilateral,
        ),
        "category": ExerciseCategory.STRENGTH,
        "movement_pattern": MovementPattern.PUSH,
        "difficulty": difficulty,
        "difficulty_score": difficulty_score,
        "family_slug": family_slug,
        "variant_label": name.split("/")[0].strip()[:80],
        "progression_level": progression_level,
        "tracking_type": tracking_type,
        "is_unilateral": is_unilateral,
        "pain_threshold_max": pain_threshold_max,
        "muscle_group": "pecho",
        "body_region": "pecho",
        "subgroups": [emphasis_region],
        "library_categories": lib_cats,
        "primary_muscles": ["pectoral mayor"],
        "secondary_muscles": ["tríceps", "deltoides anterior"],
        "emphasis_region": emphasis_region,
        "impact_level": impact_level,
        "rehabilitation": False,
        "rehabilitation_goals": [],
        "injury_conditions": [],
        "home_friendly": True,
        "requires_anchor": requires_anchor,
        "requires_bench": requires_bench,
        "requires_supervision": requires_supervision,
        "is_technical_variant": is_technical_variant,
        "sport_tags": sport_tags,
        "tags": tags,
        "equipment": equipment,
        "contraindicated": contraindicated or [],
        "cues": cues or f"Controla escápulas y alinea codos (~45°) en {name.split('/')[0].strip()}.",
        "common_mistakes": common_mistakes
        or "Abrir codos a 90° o dejar caer la zona lumbar perdiendo tensión del core.",
        "symptom_response": symptom_response
        or "Tensión muscular limpia sin pinchazo anterior en hombro (si dolor > 2/10 bajar nivel).",
        "safety_notes": safety_notes
        or "Detener si hay pinchazo en hombro anterior o dolor articular > 2/10.",
    }


def build_chest_library() -> list[dict]:
    """105 variantes de Pecho en casa con niveles secuenciales coherentes (base -> banda -> lastre/declinado)."""
    bw = ["bodyweight"]
    db = ["dumbbells"]
    rb = ["resistance_bands"]
    bb = ["barbell_rack"]

    return [
        # --- 1. Peso corporal + Progresiones con banda/lastre unificadas en la misma familia (1 - 24) ---
        _chest_item("Knee Push-up / Flexión de rodillas", difficulty=ExperienceLevel.BEGINNER, difficulty_score=2, equipment=bw, family_slug="pushup", progression_level=1, pain_threshold_max=3, extra_tags=["compound"]),
        _chest_item("Incline Push-up / Flexión inclinada", difficulty=ExperienceLevel.BEGINNER, difficulty_score=2, equipment=bw, emphasis_region="inferior", family_slug="pushup", progression_level=2, requires_bench=True, pain_threshold_max=3, extra_tags=["compound"]),
        _chest_item("Banded Incline Push-up", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=4, equipment=rb, emphasis_region="inferior", family_slug="pushup", progression_level=3, requires_bench=True, extra_tags=["compound"]),
        _chest_item("Push-up / Flexión clásica", difficulty=ExperienceLevel.BEGINNER, difficulty_score=4, equipment=bw, family_slug="pushup", progression_level=4, extra_tags=["compound"]),
        _chest_item("Hand Release Push-up", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=bw, family_slug="pushup", progression_level=5, extra_tags=["compound"]),
        _chest_item("Resistance Push-up (autocarga con resistencia)", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=bw, family_slug="pushup", progression_level=6, extra_tags=["compound"]),
        _chest_item("Band Push-up", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=6, equipment=rb, family_slug="pushup", progression_level=7, extra_tags=["compound"]),
        _chest_item("Weighted Push-up", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=6, equipment=["weighted_backpack", "weighted_vest"], family_slug="pushup", progression_level=8, extra_tags=["weighted", "compound"]),
        _chest_item("Decline Push-up / Flexión declinada", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=6, equipment=bw, emphasis_region="clavicular", family_slug="pushup", progression_level=9, requires_bench=True, contraindicated=["shoulder_impingement"], extra_tags=["compound"]),
        _chest_item("Banded Decline Push-up", difficulty=ExperienceLevel.ADVANCED, difficulty_score=7, equipment=rb, emphasis_region="clavicular", family_slug="pushup", progression_level=10, requires_bench=True, contraindicated=["shoulder_impingement"], extra_tags=["compound"]),
        _chest_item("Deficit Push-up", difficulty=ExperienceLevel.ADVANCED, difficulty_score=7, equipment=bw, family_slug="pushup", progression_level=11, contraindicated=["shoulder_impingement"], extra_tags=["compound"]),

        _chest_item("Wide Push-up / Flexión abierta", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=bw, family_slug="pushup-stance", progression_level=1, contraindicated=["shoulder_impingement"], extra_tags=["compound"]),
        _chest_item("Close Grip Push-up", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=6, equipment=bw, family_slug="pushup-stance", progression_level=2, contraindicated=["wrist_elbow"], extra_tags=["compound"]),
        _chest_item("Diamond Push-up", difficulty=ExperienceLevel.ADVANCED, difficulty_score=7, equipment=bw, family_slug="pushup-stance", progression_level=3, contraindicated=["wrist_elbow", "shoulder_impingement"], extra_tags=["compound"]),
        _chest_item("Feet Elevated Wide Push-up", difficulty=ExperienceLevel.ADVANCED, difficulty_score=7, equipment=bw, emphasis_region="clavicular", family_slug="pushup-stance", progression_level=4, requires_bench=True, contraindicated=["shoulder_impingement"], extra_tags=["compound"]),

        _chest_item("Staggered Push-up", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=bw, family_slug="pushup-unilateral", progression_level=1, is_unilateral=True, extra_tags=["compound"]),
        _chest_item("Uneven Push-up", difficulty=ExperienceLevel.ADVANCED, difficulty_score=7, equipment=bw, family_slug="pushup-unilateral", progression_level=2, is_unilateral=True, contraindicated=["wrist_elbow"], extra_tags=["compound"]),
        _chest_item("Archer Push-up", difficulty=ExperienceLevel.ADVANCED, difficulty_score=8, equipment=bw, family_slug="pushup-unilateral", progression_level=3, is_unilateral=True, contraindicated=["shoulder_impingement", "wrist_elbow"], extra_tags=["compound"]),
        _chest_item("Typewriter Push-up", difficulty=ExperienceLevel.ADVANCED, difficulty_score=8, equipment=bw, family_slug="pushup-unilateral", progression_level=4, is_unilateral=True, contraindicated=["shoulder_impingement", "wrist_elbow"], extra_tags=["compound"]),
        _chest_item("One Arm Knee Push-up", difficulty=ExperienceLevel.ADVANCED, difficulty_score=8, equipment=bw, family_slug="pushup-unilateral", progression_level=5, is_unilateral=True, pain_threshold_max=1, contraindicated=["wrist_elbow", "shoulder_impingement"], extra_tags=["compound"]),
        _chest_item("One Arm Push-up", difficulty=ExperienceLevel.ADVANCED, difficulty_score=10, equipment=bw, family_slug="pushup-unilateral", progression_level=6, is_unilateral=True, pain_threshold_max=0, contraindicated=["wrist_elbow", "shoulder_impingement"], extra_tags=["compound"]),

        _chest_item("Explosive Push-up", difficulty=ExperienceLevel.ADVANCED, difficulty_score=7, equipment=bw, family_slug="pushup-plyo", progression_level=1, impact_level="high", pain_threshold_max=1, contraindicated=["wrist_elbow", "shoulder_impingement"], extra_tags=["explosive", "compound"]),
        _chest_item("Clap Push-up", difficulty=ExperienceLevel.ADVANCED, difficulty_score=8, equipment=bw, family_slug="pushup-plyo", progression_level=2, impact_level="high", pain_threshold_max=0, contraindicated=["wrist_elbow", "shoulder_impingement"], extra_tags=["explosive", "compound"]),
        _chest_item("Plyometric Push-up", difficulty=ExperienceLevel.ADVANCED, difficulty_score=8, equipment=bw, family_slug="pushup-plyo", progression_level=3, impact_level="high", pain_threshold_max=0, contraindicated=["wrist_elbow", "shoulder_impingement"], extra_tags=["explosive", "compound"]),

        _chest_item("Forward Lean Push-up", difficulty=ExperienceLevel.ADVANCED, difficulty_score=7, equipment=bw, emphasis_region="clavicular", family_slug="pushup-lean", progression_level=1, contraindicated=["wrist_elbow"], extra_tags=["compound"]),
        _chest_item("Pseudo Planche Push-up", difficulty=ExperienceLevel.ADVANCED, difficulty_score=9, equipment=bw, emphasis_region="clavicular", family_slug="pushup-lean", progression_level=2, contraindicated=["wrist_elbow", "shoulder_impingement"], extra_tags=["compound"]),
        _chest_item("Hindu Push-up", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=6, equipment=bw, emphasis_region="clavicular", family_slug="pushup-flow", progression_level=1, contraindicated=["shoulder_impingement", "lower_back"], extra_tags=["compound"]),
        _chest_item("Dive Bomber Push-up", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=6, equipment=bw, emphasis_region="clavicular", family_slug="pushup-flow", progression_level=2, contraindicated=["shoulder_impingement", "lower_back"], extra_tags=["compound"]),

        # --- 2. Mancuernas (escalera Floor -> Bench -> Incline/Decline -> Unilateral) ---
        _chest_item("Neutral Grip Dumbbell Press", difficulty=ExperienceLevel.BEGINNER, difficulty_score=4, equipment=db, family_slug="db-chest-press", progression_level=1, pain_threshold_max=3, extra_tags=["compound"]),
        _chest_item("Dumbbell Floor Press", difficulty=ExperienceLevel.BEGINNER, difficulty_score=4, equipment=db, family_slug="db-chest-press", progression_level=2, pain_threshold_max=3, extra_tags=["compound"], safety_notes="El suelo limita la bajada y protege la cápsula anterior del hombro."),
        _chest_item("Single Arm Dumbbell Floor Press", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=db, family_slug="db-chest-press", progression_level=3, is_unilateral=True, extra_tags=["compound"]),
        _chest_item("Alternating Dumbbell Floor Press", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=db, family_slug="db-chest-press", progression_level=4, is_unilateral=True, extra_tags=["compound"]),
        _chest_item("Dumbbell Bench Press", difficulty=ExperienceLevel.BEGINNER, difficulty_score=5, equipment=db, family_slug="db-chest-press", progression_level=5, requires_bench=True, extra_tags=["compound"]),
        _chest_item("Incline Dumbbell Press", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=6, equipment=db, emphasis_region="clavicular", family_slug="db-chest-press", progression_level=6, requires_bench=True, extra_tags=["compound"]),
        _chest_item("Decline Dumbbell Press", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=6, equipment=db, emphasis_region="inferior", family_slug="db-chest-press", progression_level=7, requires_bench=True, extra_tags=["compound"]),
        _chest_item("Dumbbell Crush Press", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=db, family_slug="db-chest-press", progression_level=8, extra_tags=["compound"]),
        _chest_item("Dumbbell Hex Press", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=db, family_slug="db-chest-press", progression_level=9, extra_tags=["compound"]),
        _chest_item("Dumbbell Squeeze Press", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=6, equipment=db, family_slug="db-chest-press", progression_level=10, requires_bench=True, extra_tags=["compound"]),
        _chest_item("Dumbbell Press with Rotation", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=6, equipment=db, family_slug="db-chest-press", progression_level=11, extra_tags=["compound"]),
        _chest_item("Single Arm Dumbbell Bench Press", difficulty=ExperienceLevel.ADVANCED, difficulty_score=7, equipment=db, family_slug="db-chest-press", progression_level=12, is_unilateral=True, requires_bench=True, extra_tags=["compound"]),
        _chest_item("Incline Dumbbell Squeeze Press", difficulty=ExperienceLevel.ADVANCED, difficulty_score=7, equipment=db, emphasis_region="clavicular", family_slug="db-chest-press", progression_level=13, requires_bench=True, extra_tags=["compound"]),

        _chest_item("Dumbbell Floor Fly", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=4, equipment=db, family_slug="db-chest-fly", progression_level=1, pain_threshold_max=3, extra_tags=["isolation"]),
        _chest_item("Dumbbell Around the World", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=db, family_slug="db-chest-fly", progression_level=2, contraindicated=["shoulder_impingement"], extra_tags=["isolation"]),
        _chest_item("Dumbbell Pullover", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=db, emphasis_region="inferior", family_slug="db-chest-fly", progression_level=3, requires_bench=True, contraindicated=["shoulder_impingement"], extra_tags=["isolation"]),
        _chest_item("Flat Dumbbell Chest Fly", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=db, family_slug="db-chest-fly", progression_level=4, requires_bench=True, contraindicated=["shoulder_impingement"], extra_tags=["isolation"]),
        _chest_item("Incline Dumbbell Fly", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=6, equipment=db, emphasis_region="clavicular", family_slug="db-chest-fly", progression_level=5, requires_bench=True, contraindicated=["shoulder_impingement"], extra_tags=["isolation"]),
        _chest_item("Decline Dumbbell Fly", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=6, equipment=db, emphasis_region="inferior", family_slug="db-chest-fly", progression_level=6, requires_bench=True, contraindicated=["shoulder_impingement"], extra_tags=["isolation"]),
        _chest_item("Dumbbell Fly to Press", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=6, equipment=db, family_slug="db-chest-fly", progression_level=7, contraindicated=["shoulder_impingement"], extra_tags=["compound"]),

        # --- 3. Bandas elásticas (escalera progresiva ordenada) ---
        _chest_item("Isometric Band Chest Press", difficulty=ExperienceLevel.BEGINNER, difficulty_score=3, equipment=rb, family_slug="band-chest-press", progression_level=1, tracking_type=ExerciseTrackingType.TIME_SECONDS, pain_threshold_max=3, extra_tags=["isometric"]),
        _chest_item("Seated Band Chest Press", difficulty=ExperienceLevel.BEGINNER, difficulty_score=3, equipment=rb, family_slug="band-chest-press", progression_level=2, requires_anchor=True, pain_threshold_max=3, extra_tags=["compound"]),
        _chest_item("Standing Band Chest Press", difficulty=ExperienceLevel.BEGINNER, difficulty_score=3, equipment=rb, family_slug="band-chest-press", progression_level=3, requires_anchor=True, pain_threshold_max=3, extra_tags=["compound"]),
        _chest_item("Resistance Band Floor Press", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=4, equipment=rb, family_slug="band-chest-press", progression_level=4, extra_tags=["compound"]),
        _chest_item("Alternating Band Chest Press", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=rb, family_slug="band-chest-press", progression_level=5, is_unilateral=True, requires_anchor=True, extra_tags=["compound"]),
        _chest_item("Single Arm Band Chest Press", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=rb, family_slug="band-chest-press", progression_level=6, is_unilateral=True, requires_anchor=True, extra_tags=["compound"]),
        _chest_item("Band Squeeze Press", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=rb, family_slug="band-chest-press", progression_level=7, extra_tags=["compound"]),
        _chest_item("Band Chest Press with Pause", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=rb, family_slug="band-chest-press", progression_level=8, extra_tags=["compound"]),
        _chest_item("Single Arm Standing Press with Rotation", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=rb, family_slug="band-chest-press", progression_level=9, is_unilateral=True, requires_anchor=True, extra_tags=["compound"]),
        _chest_item("Explosive Band Chest Press", difficulty=ExperienceLevel.ADVANCED, difficulty_score=7, equipment=rb, family_slug="band-chest-press", progression_level=10, impact_level="moderate", requires_anchor=True, extra_tags=["explosive", "compound"]),

        _chest_item("Standing Band Chest Fly", difficulty=ExperienceLevel.BEGINNER, difficulty_score=3, equipment=rb, family_slug="band-chest-fly", progression_level=1, requires_anchor=True, pain_threshold_max=3, extra_tags=["isolation"]),
        _chest_item("Band Around the World", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=4, equipment=rb, family_slug="band-chest-fly", progression_level=2, extra_tags=["isolation"]),
        _chest_item("Band Chest Pullover", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=4, equipment=rb, emphasis_region="inferior", family_slug="band-chest-fly", progression_level=3, requires_anchor=True, extra_tags=["isolation"]),
        _chest_item("Low-to-High Band Fly", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=4, equipment=rb, emphasis_region="clavicular", family_slug="band-chest-fly", progression_level=4, requires_anchor=True, extra_tags=["isolation"]),
        _chest_item("High-to-Low Band Fly", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=4, equipment=rb, emphasis_region="inferior", family_slug="band-chest-fly", progression_level=5, requires_anchor=True, extra_tags=["isolation"]),
        _chest_item("Band Crossover", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=rb, family_slug="band-chest-fly", progression_level=6, requires_anchor=True, extra_tags=["isolation"]),
        _chest_item("Single Arm Band Fly", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=rb, family_slug="band-chest-fly", progression_level=7, is_unilateral=True, requires_anchor=True, extra_tags=["isolation"]),

        # --- 4. Barra y discos en casa (escalera ordenada) ---
        _chest_item("Barbell Floor Press", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=bb, family_slug="barbell-chest", progression_level=1, pain_threshold_max=3, requires_supervision=True, extra_tags=["compound"]),
        _chest_item("Barbell Bench Press", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=6, equipment=bb, family_slug="barbell-chest", progression_level=2, requires_bench=True, requires_supervision=True, extra_tags=["compound"]),
        _chest_item("Incline Barbell Bench Press", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=6, equipment=bb, emphasis_region="clavicular", family_slug="barbell-chest", progression_level=3, requires_bench=True, requires_supervision=True, extra_tags=["compound"]),
        _chest_item("Decline Barbell Bench Press", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=6, equipment=bb, emphasis_region="inferior", family_slug="barbell-chest", progression_level=4, requires_bench=True, requires_supervision=True, extra_tags=["compound"]),
        _chest_item("Close Grip Bench Press", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=6, equipment=bb, family_slug="barbell-chest", progression_level=5, requires_bench=True, contraindicated=["wrist_elbow"], extra_tags=["compound"]),
        _chest_item("Wide Grip Bench Press", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=6, equipment=bb, family_slug="barbell-chest", progression_level=6, requires_bench=True, contraindicated=["shoulder_impingement"], extra_tags=["compound"]),
        _chest_item("Reverse Grip Bench Press", difficulty=ExperienceLevel.ADVANCED, difficulty_score=7, equipment=bb, emphasis_region="clavicular", family_slug="barbell-chest", progression_level=7, requires_bench=True, requires_supervision=True, contraindicated=["wrist_elbow"], extra_tags=["compound"]),
        _chest_item("Paused Bench Press", difficulty=ExperienceLevel.ADVANCED, difficulty_score=7, equipment=bb, family_slug="barbell-chest", progression_level=8, requires_bench=True, requires_supervision=True, extra_tags=["compound"]),
        _chest_item("Board Press", difficulty=ExperienceLevel.ADVANCED, difficulty_score=7, equipment=bb, family_slug="barbell-chest", progression_level=9, requires_bench=True, requires_supervision=True, extra_tags=["compound"]),
        _chest_item("Pin Press", difficulty=ExperienceLevel.ADVANCED, difficulty_score=7, equipment=bb, family_slug="barbell-chest", progression_level=10, requires_bench=True, extra_tags=["compound"]),
        _chest_item("Spoto Press", difficulty=ExperienceLevel.ADVANCED, difficulty_score=7, equipment=bb, family_slug="barbell-chest", progression_level=11, requires_bench=True, requires_supervision=True, extra_tags=["compound"]),
        _chest_item("Larsen Press", difficulty=ExperienceLevel.ADVANCED, difficulty_score=7, equipment=bb, family_slug="barbell-chest", progression_level=12, requires_bench=True, requires_supervision=True, extra_tags=["compound"]),
        _chest_item("Incline Close Grip Bench Press", difficulty=ExperienceLevel.ADVANCED, difficulty_score=7, equipment=bb, emphasis_region="clavicular", family_slug="barbell-chest", progression_level=13, requires_bench=True, contraindicated=["wrist_elbow"], extra_tags=["compound"]),
        _chest_item("Guillotine Press", difficulty=ExperienceLevel.ADVANCED, difficulty_score=9, equipment=bb, emphasis_region="clavicular", family_slug="barbell-chest", progression_level=14, requires_bench=True, requires_supervision=True, pain_threshold_max=0, contraindicated=["shoulder_impingement"], extra_tags=["compound"], safety_notes="Solo con soportes de seguridad y hombros 100% sanos; no recomendado con dolor."),

        # --- 5. Otros implementos domésticos (niveles secuenciales por implemento) ---
        _chest_item("Ring Push-up", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=6, equipment=["rings"], family_slug="rings-chest", progression_level=1, requires_anchor=True, contraindicated=["shoulder_impingement"], extra_tags=["compound"]),
        _chest_item("Ring Chest Fly", difficulty=ExperienceLevel.ADVANCED, difficulty_score=7, equipment=["rings"], family_slug="rings-chest", progression_level=2, requires_anchor=True, contraindicated=["shoulder_impingement"], extra_tags=["isolation"]),
        _chest_item("Ring Archer Push-up", difficulty=ExperienceLevel.ADVANCED, difficulty_score=8, equipment=["rings"], family_slug="rings-chest", progression_level=3, is_unilateral=True, requires_anchor=True, contraindicated=["shoulder_impingement"], extra_tags=["compound"]),

        _chest_item("Suspension Trainer Chest Press", difficulty=ExperienceLevel.BEGINNER, difficulty_score=4, equipment=["trx"], family_slug="trx-chest", progression_level=1, requires_anchor=True, pain_threshold_max=3, extra_tags=["compound"]),
        _chest_item("Suspension Trainer Push-up", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=6, equipment=["trx"], family_slug="trx-chest", progression_level=2, requires_anchor=True, extra_tags=["compound"]),
        _chest_item("Suspension Trainer Chest Fly", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=6, equipment=["trx"], family_slug="trx-chest", progression_level=3, requires_anchor=True, contraindicated=["shoulder_impingement"], extra_tags=["isolation"]),

        _chest_item("Medicine Ball Chest Press", difficulty=ExperienceLevel.BEGINNER, difficulty_score=4, equipment=["medicine_ball"], family_slug="medball-chest", progression_level=1, impact_level="moderate", extra_tags=["explosive", "compound"]),
        _chest_item("Medicine Ball Push-up", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=["medicine_ball"], family_slug="medball-chest", progression_level=2, contraindicated=["wrist_elbow"], extra_tags=["compound"]),
        _chest_item("Medicine Ball Squeeze Press", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=["medicine_ball"], family_slug="medball-chest", progression_level=3, extra_tags=["compound"]),

        _chest_item("Parallette Push-up", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=["parallettes"], family_slug="parallettes-chest", progression_level=1, extra_tags=["compound"]),
        _chest_item("Deficit Parallette Push-up", difficulty=ExperienceLevel.ADVANCED, difficulty_score=7, equipment=["parallettes"], family_slug="parallettes-chest", progression_level=2, contraindicated=["shoulder_impingement"], extra_tags=["compound"]),

        _chest_item("Plate Front Press", difficulty=ExperienceLevel.BEGINNER, difficulty_score=4, equipment=["weight_plate"], family_slug="plate-chest", progression_level=1, extra_tags=["compound"]),
        _chest_item("Plate Squeeze Press", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=["weight_plate"], family_slug="plate-chest", progression_level=2, extra_tags=["compound"]),
        _chest_item("Landmine Chest Press", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=["landmine"], emphasis_region="clavicular", family_slug="landmine-chest", progression_level=1, extra_tags=["compound"]),

        # --- 6. Variantes técnicas separadas (`is_technical_variant=True` para no duplicar rutinas) ---
        _chest_item("Top Position Push-up Hold", difficulty=ExperienceLevel.BEGINNER, difficulty_score=3, equipment=bw, family_slug="pushup-tech", progression_level=1, is_technical_variant=True, tracking_type=ExerciseTrackingType.TIME_SECONDS, pain_threshold_max=3, extra_tags=["isometric"]),
        _chest_item("Partial Range Push-up", difficulty=ExperienceLevel.BEGINNER, difficulty_score=3, equipment=bw, family_slug="pushup-tech", progression_level=2, is_technical_variant=True, pain_threshold_max=3, extra_tags=["compound"]),
        _chest_item("Isometric Push-up Hold", difficulty=ExperienceLevel.BEGINNER, difficulty_score=4, equipment=bw, family_slug="pushup-tech", progression_level=3, is_technical_variant=True, tracking_type=ExerciseTrackingType.TIME_SECONDS, extra_tags=["isometric"]),
        _chest_item("Eccentric Push-up", difficulty=ExperienceLevel.BEGINNER, difficulty_score=4, equipment=bw, family_slug="pushup-tech", progression_level=4, is_technical_variant=True, pain_threshold_max=3, extra_tags=["compound"]),
        _chest_item("Bottom Position Push-up Hold", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=bw, family_slug="pushup-tech", progression_level=5, is_technical_variant=True, tracking_type=ExerciseTrackingType.TIME_SECONDS, extra_tags=["isometric"]),
        _chest_item("Tempo Push-up", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=bw, family_slug="pushup-tech", progression_level=6, is_technical_variant=True, extra_tags=["compound"]),
        _chest_item("Pause Push-up", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=bw, family_slug="pushup-tech", progression_level=7, is_technical_variant=True, extra_tags=["compound"]),
        _chest_item("AMRAP Push-up", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=5, equipment=bw, family_slug="pushup-tech", progression_level=8, is_technical_variant=True, extra_tags=["compound"]),
        _chest_item("1½ Rep Push-up", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=6, equipment=bw, family_slug="pushup-tech", progression_level=9, is_technical_variant=True, extra_tags=["compound"]),
        _chest_item("Mechanical Drop Set Push-up", difficulty=ExperienceLevel.INTERMEDIATE, difficulty_score=6, equipment=bw, family_slug="pushup-tech", progression_level=10, is_technical_variant=True, extra_tags=["compound"]),
        _chest_item("Deficit Tempo Push-up", difficulty=ExperienceLevel.ADVANCED, difficulty_score=7, equipment=bw, family_slug="pushup-tech", progression_level=11, is_technical_variant=True, contraindicated=["shoulder_impingement"], extra_tags=["compound"]),
        _chest_item("Banded Tempo Push-up", difficulty=ExperienceLevel.ADVANCED, difficulty_score=7, equipment=rb, family_slug="pushup-tech", progression_level=12, is_technical_variant=True, extra_tags=["compound"]),
    ]
