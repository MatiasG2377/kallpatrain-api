import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base

if TYPE_CHECKING:
    from app.models.athlete_metric import AthleteMetric
    from app.models.equipment import UserEquipment
    from app.models.limitation import UserLimitation
    from app.models.race_event import UserRaceEvent
    from app.models.user_profile import UserProfile


class UserRole(str, enum.Enum):
    """Enumeración de roles de usuario."""

    ADMIN = "admin"
    USER = "user"


class User(Base):
    """Modelo de usuario."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str | None] = mapped_column(String(255), nullable=True)
    full_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role"),
        default=UserRole.USER,
    )
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    profile: Mapped["UserProfile | None"] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        uselist=False,
    )
    metrics: Mapped[list["AthleteMetric"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    equipment_links: Mapped[list["UserEquipment"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    limitations: Mapped[list["UserLimitation"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    race_events: Mapped[list["UserRaceEvent"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )