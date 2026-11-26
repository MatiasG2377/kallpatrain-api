import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.user_profile import _enum_values

if TYPE_CHECKING:
    from app.models.user import User


class LimitationSeverity(str, enum.Enum):
    MILD = "mild"
    MODERATE = "moderate"
    SEVERE = "severe"


class InjuryTag(Base):
    """Catálogo interno de regiones anatómicas / lesiones para filtrar ejercicios."""

    __tablename__ = "injury_tags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    body_region: Mapped[str] = mapped_column(String(60), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    user_limitations: Mapped[list["UserLimitation"]] = relationship(
        back_populates="injury_tag",
        cascade="all, delete-orphan",
    )


class UserLimitation(Base):
    """Limitaciones físicas y escala de dolor reportadas por el usuario."""

    __tablename__ = "user_limitations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    injury_tag_id: Mapped[int] = mapped_column(
        ForeignKey("injury_tags.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    severity: Mapped[LimitationSeverity] = mapped_column(
        Enum(LimitationSeverity, name="limitation_severity", values_callable=_enum_values),
        nullable=False,
    )
    current_pain_level: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    triggers_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    reported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    user: Mapped["User"] = relationship(back_populates="limitations")
    injury_tag: Mapped["InjuryTag"] = relationship(back_populates="user_limitations")
