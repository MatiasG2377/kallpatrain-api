"""Modelos ORM de SQLAlchemy."""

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

__all__ = [
    "AgentTriggerAction",
    "AiAgent",
    "AthleteMetric",
    "BiologicalSex",
    "CoachingTone",
    "Equipment",
    "EquipmentCategory",
    "Exercise",
    "ExerciseCategory",
    "ExperienceLevel",
    "InjuryTag",
    "LimitationSeverity",
    "MetricSource",
    "MetricType",
    "MovementPattern",
    "NutritionFocus",
    "OccupationActivityLevel",
    "PreferredTrainingWindow",
    "RaceDistance",
    "RacePriority",
    "TrainingGoal",
    "TrainingLocation",
    "UnitSystem",
    "UpcomingRace",
    "User",
    "UserEquipment",
    "UserLimitation",
    "UserProfile",
    "UserRaceEvent",
    "UserRole",
]
