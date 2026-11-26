"""Seed idempotente para catálogos base de equipamiento y lesiones."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.equipment import Equipment, EquipmentCategory
from app.models.limitation import InjuryTag

DEFAULT_EQUIPMENT: list[tuple[str, str, EquipmentCategory]] = [
    ("bodyweight", "Peso corporal (sin equipo)", EquipmentCategory.STRENGTH),
    ("resistance_bands", "Bandas de resistencia", EquipmentCategory.REHAB),
    ("dumbbells", "Mancuernas", EquipmentCategory.STRENGTH),
    ("barbell_rack", "Barra y discos / Rack", EquipmentCategory.STRENGTH),
    ("kettlebell", "Kettlebell / Pesa rusa", EquipmentCategory.STRENGTH),
    ("pullup_bar", "Barra de dominadas", EquipmentCategory.STRENGTH),
    ("bench_box", "Banco o cajón / Escalón", EquipmentCategory.STRENGTH),
    ("jump_rope", "Cuerda para saltar", EquipmentCategory.CARDIO),
    ("treadmill", "Cinta de correr", EquipmentCategory.CARDIO),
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
            db.add(InjuryTag(slug=slug, name=name, body_region=body_region, is_active=True))

    db.commit()
