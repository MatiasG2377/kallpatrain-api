import enum
import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import Date, DateTime, Enum, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.user_profile import RaceDistance, _enum_values

if TYPE_CHECKING:
    from app.models.user import User


class RacePriority(str, enum.Enum):
    A = "A"
    B = "B"
    C = "C"


class UserRaceEvent(Base):
    """Eventos o carreras de temporada (prioridad A/B/C) planificados por el atleta."""

    __tablename__ = "user_race_events"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    event_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    distance: Mapped[RaceDistance] = mapped_column(
        Enum(RaceDistance, name="race_distance", values_callable=_enum_values),
        nullable=False,
    )
    event_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    priority: Mapped[RacePriority] = mapped_column(
        Enum(RacePriority, name="race_priority", values_callable=_enum_values),
        default=RacePriority.A,
        nullable=False,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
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

    user: Mapped["User"] = relationship(back_populates="race_events")
