from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Equipment, ResourceEquipment


class EquipmentRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def find_by_id(self, equipment_id: int) -> Equipment | None:
        return await self.session.get(Equipment, equipment_id)

    async def list_equipment(self, resource_id: int | None = None) -> list[Equipment]:
        query = select(Equipment).order_by(Equipment.id)
        if resource_id is not None:
            query = query.join(ResourceEquipment).where(
                ResourceEquipment.resource_id == resource_id
            )
        return list(await self.session.scalars(query))

    async def create(self, name: str) -> Equipment | None:
        statement = (
            insert(Equipment)
            .values(name=name)
            .on_conflict_do_nothing(constraint="uq_equipment_name")
            .returning(Equipment)
        )
        return await self.session.scalar(statement)

    async def assign(self, resource_id: int, equipment_id: int) -> bool:
        statement = (
            insert(ResourceEquipment)
            .values(resource_id=resource_id, equipment_id=equipment_id)
            .on_conflict_do_nothing(index_elements=["resource_id", "equipment_id"])
            .returning(ResourceEquipment.equipment_id)
        )
        return await self.session.scalar(statement) is not None

    async def remove(self, resource_id: int, equipment_id: int) -> bool:
        statement = (
            delete(ResourceEquipment)
            .where(
                ResourceEquipment.resource_id == resource_id,
                ResourceEquipment.equipment_id == equipment_id,
            )
            .returning(ResourceEquipment.equipment_id)
        )
        return await self.session.scalar(statement) is not None
