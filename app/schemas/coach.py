from pydantic import BaseModel, Field


class CoachChatRequest(BaseModel):
    """Mensaje del atleta para el agente conversacional Coach IA."""

    message: str = Field(min_length=1, max_length=1200)


class CoachChatResponse(BaseModel):
    """Respuesta contextual del Coach IA respetando guardrails clínicos."""

    reply: str
    agent_key: str = "coach_chat"
    generation_mode: str
    safety_note: str | None = None


class WeeklyReviewResponse(BaseModel):
    """Resumen y recomendaciones de adherencia semanal generados por weekly_reviewer."""

    summary: str
    highlights: list[str]
    recommendations: list[str]
    completed_sessions: int
    total_sessions: int
    agent_key: str = "weekly_reviewer"
    generation_mode: str
