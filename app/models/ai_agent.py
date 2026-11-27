import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import JSON, Boolean, DateTime, Enum, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.user_profile import _enum_values


class AgentTriggerAction(str, enum.Enum):
    ON_ONBOARDING_COMPLETE = "on_onboarding_complete"
    ON_GENERATE_WEEKLY_PLAN = "on_generate_weekly_plan"
    ON_PAIN_REPORT = "on_pain_report"
    ON_WORKOUT_COMPLETE = "on_workout_complete"
    ON_CHAT_COACH = "on_chat_coach"
    MANUAL = "manual"


class AiAgent(Base):
    """Definición versionada de agentes de IA, prompts y reglas de disparo."""

    __tablename__ = "ai_agents"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    key: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    role_description: Mapped[str] = mapped_column(String(255), nullable=False)
    trigger_action: Mapped[AgentTriggerAction] = mapped_column(
        Enum(
            AgentTriggerAction,
            name="agent_trigger_action",
            values_callable=_enum_values,
        ),
        nullable=False,
    )
    model_name: Mapped[str] = mapped_column(
        String(80),
        default="gemini-2.5-flash",
        nullable=False,
    )
    temperature: Mapped[Decimal] = mapped_column(
        Numeric(3, 2),
        default=Decimal("0.30"),
        nullable=False,
    )
    max_tokens: Mapped[int] = mapped_column(Integer, default=2048, nullable=False)
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    prompt_template: Mapped[str] = mapped_column(Text, nullable=False)
    allowed_tools: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
