from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Booking, Resource, ResourceEquipment


class ResourceRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def add(self, resource: Resource) -> None:
        self.session.add(resource)
        await self.session.flush()

    async def find_by_id(self, resource_id: int) -> Resource | None:
        return await self.session.get(Resource, resource_id)

    async def list_page(
        self,
        is_active: bool | None,
        limit: int,
        offset: int,
        *,
        equipment_id: int | None = None,
    ) -> tuple[list[Resource], int]:
        query = select(Resource)
        if is_active is not None:
            query = query.where(Resource.is_active == is_active)

        if equipment_id is not None:
            assigned = select(ResourceEquipment.resource_id).where(
                ResourceEquipment.equipment_id == equipment_id
            )
            query = query.where(Resource.id.in_(assigned))

        count = select(func.count()).select_from(query.subquery())
        total = await self.session.scalar(count)
        page = query.order_by(Resource.id).offset(offset).limit(limit)
        resources = await self.session.scalars(page)
        return list(resources), total

    async def occupied_intervals(
        self, resource_id: int, day_start: datetime, day_end: datetime
    ) -> list[tuple[datetime, datetime]]:
        query = (
            select(Booking.starts_at, Booking.ends_at)
            .where(
                Booking.resource_id == resource_id,
                Booking.status.in_(("pending", "confirmed")),
                Booking.starts_at < day_end,
                Booking.ends_at > day_start,
            )
            .order_by(Booking.starts_at)
        )
        result = await self.session.execute(query)
        return [(start, end) for start, end in result]
