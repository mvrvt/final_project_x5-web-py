from sqlalchemy import BigInteger, ForeignKey, Identity, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Equipment(Base):
    __tablename__ = "equipment"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))

    __table_args__ = (UniqueConstraint("name", name="uq_equipment_name"),)


class ResourceEquipment(Base):
    __tablename__ = "resource_equipment"

    resource_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("resources.id", ondelete="CASCADE"), primary_key=True
    )
    equipment_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("equipment.id"), primary_key=True
    )

    __table_args__ = (
        Index("ix_resource_equipment_equipment_resource", "equipment_id", "resource_id"),
    )
