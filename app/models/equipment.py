import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.user_profile import _enum_values

if TYPE_CHECKING:
    from app.models.user import User


class EquipmentCategory(str, enum.Enum):
    STRENGTH = "strength"
    CARDIO = "cardio"
    REHAB = "rehab"
    WEARABLE = "wearable"


class Equipment(Base):
    """Catálogo interno de equipamiento disponible para entrenar."""

    __tablename__ = "equipment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[EquipmentCategory] = mapped_column(
        Enum(EquipmentCategory, name="equipment_category", values_callable=_enum_values),
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    user_links: Mapped[list["UserEquipment"]] = relationship(
        back_populates="equipment",
        cascade="all, delete-orphan",
    )


class UserEquipment(Base):
    """Relación N:M entre usuarios y su equipamiento disponible."""

    __tablename__ = "user_equipment"
    __table_args__ = (
        UniqueConstraint("user_id", "equipment_id", name="uq_user_equipment"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    equipment_id: Mapped[int] = mapped_column(
        ForeignKey("equipment.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    user: Mapped["User"] = relationship(back_populates="equipment_links")
    equipment: Mapped["Equipment"] = relationship(back_populates="user_links")
