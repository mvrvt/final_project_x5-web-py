from datetime import datetime
from typing import Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_serializer,
    field_validator,
)

from app.schemas.pagination import Pagination
from app.schemas.types import DatabaseText
from app.timezone import MSK

BookingStatus = Literal["pending", "confirmed", "cancelled"]


class CreateBookingRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    resource_id: int = Field(strict=True, ge=1, le=2**63 - 1)
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    comment: DatabaseText | None = Field(default=None, max_length=500)

    @field_validator("starts_at", "ends_at")
    @classmethod
    def normalize_time(cls, value: datetime) -> datetime:
        try:
            return value.astimezone(MSK)
        except OverflowError:
            raise ValueError("Дата вне допустимого диапазона") from None


class BookingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    resource_id: int
    user_id: int
    starts_at: datetime
    ends_at: datetime
    status: BookingStatus
    comment: str | None
    created_at: datetime
    calendar_data_stale: bool

    @field_serializer("starts_at", "ends_at")
    def as_moscow_time(self, value: datetime) -> datetime:
        return value.astimezone(MSK)


class BookingList(BaseModel):
    data: list[BookingResponse]
    pagination: Pagination
