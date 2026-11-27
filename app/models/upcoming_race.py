import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Enum, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.user_profile import RaceDistance, _enum_values


class UpcomingRace(Base):
    """Catálogo curado de próximas carreras oficiales gestionadas desde el backoffice."""

    __tablename__ = "upcoming_races"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    country: Mapped[str | None] = mapped_column(String(80), nullable=True)
    altitude_meters: Mapped[int | None] = mapped_column(Integer, nullable=True)
    distance: Mapped[RaceDistance] = mapped_column(
        Enum(RaceDistance, name="race_distance", values_callable=_enum_values),
        nullable=False,
    )
    race_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    registration_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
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
