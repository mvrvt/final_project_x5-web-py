from datetime import date, datetime, time, timedelta

from app.domain_errors import ForbiddenError, NotFoundError, ValidationError
from app.models import Resource, User
from app.repositories.resources import ResourceRepository
from app.schemas.pagination import Pagination
from app.schemas.resources import (
    AvailabilityResponse,
    AvailabilitySlot,
    CreateResourceRequest,
    ResourceList,
    ResourceResponse,
)
from app.timezone import MSK


def free_slots(
    day_start: datetime,
    day_end: datetime,
    occupied: list[tuple[datetime, datetime]],
) -> list[AvailabilitySlot]:
    slots = []
    cursor = day_start
    for start, end in occupied:
        start = max(day_start, start.astimezone(MSK))
        end = min(day_end, end.astimezone(MSK))
        if cursor < start:
            slots.append(AvailabilitySlot(starts_at=cursor, ends_at=start))
        cursor = max(cursor, end)

    if cursor < day_end:
        slots.append(AvailabilitySlot(starts_at=cursor, ends_at=day_end))
    return slots


class ResourceService:
    def __init__(self, resources: ResourceRepository, user: User):
        self.resources = resources
        self.user = user

    async def create(self, request: CreateResourceRequest) -> ResourceResponse:
        if self.user.role != "admin":
            raise ForbiddenError("Создавать переговорки может только администратор")

        resource = Resource(**request.model_dump())
        async with self.resources.session.begin():
            await self.resources.add(resource)
        return ResourceResponse.model_validate(resource)

    async def list_resources(
        self,
        is_active: bool | None,
        limit: int,
        offset: int,
        *,
        equipment_id: int | None = None,
    ) -> ResourceList:
        limit = min(limit, 100)
        resources, total = await self.resources.list_page(
            is_active, limit, offset, equipment_id=equipment_id
        )
        return ResourceList(
            data=[ResourceResponse.model_validate(room) for room in resources],
            pagination=Pagination.for_page(total, limit, offset),
        )

    async def get(self, resource_id: int) -> ResourceResponse:
        resource = await self.resources.find_by_id(resource_id)
        if resource is None:
            raise NotFoundError("Переговорка не найдена")
        return ResourceResponse.model_validate(resource)

    async def availability(self, resource_id: int, day: date) -> AvailabilityResponse:
        resource = await self.get(resource_id)
        if not resource.is_active:
            return AvailabilityResponse(resource_id=resource_id, date=day, slots=[])

        if day == date.max:
            raise ValidationError(
                "Дата вне допустимого диапазона",
                details=[
                    {
                        "field": "date",
                        "issue": "maximum",
                        "message": "Для выбранной даты нельзя определить конец суток",
                    }
                ],
            )
        day_start = datetime.combine(day, time.min, tzinfo=MSK)
        day_end = day_start + timedelta(days=1)
        occupied = await self.resources.occupied_intervals(resource_id, day_start, day_end)
        return AvailabilityResponse(
            resource_id=resource_id,
            date=day,
            slots=free_slots(day_start, day_end, occupied),
        )
