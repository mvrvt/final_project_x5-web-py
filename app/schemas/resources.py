from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.pagination import Pagination
from app.schemas.types import DatabaseText


class CreateResourceRequest(BaseModel):
    name: DatabaseText = Field(min_length=1, max_length=120)
    capacity: int = Field(strict=True, ge=1, le=500)
    is_active: bool = Field(default=True, strict=True)


class ResourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    capacity: int
    is_active: bool
    created_at: datetime


class ResourceList(BaseModel):
    data: list[ResourceResponse]
    pagination: Pagination


class AvailabilitySlot(BaseModel):
    starts_at: datetime
    ends_at: datetime


class AvailabilityResponse(BaseModel):
    resource_id: int
    date: date
    slots: list[AvailabilitySlot]
