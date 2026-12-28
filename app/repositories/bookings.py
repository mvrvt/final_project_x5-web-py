from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Booking, IdempotencyRecord, User
from app.schemas.bookings import BookingStatus

ACTIVE_STATUSES = ("pending", "confirmed")


class BookingRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def lock_user(self, user_id: int) -> None:
        query = select(User.id).where(User.id == user_id).with_for_update()
        await self.session.execute(query)

    async def find_record(self, user_id: int, key: UUID) -> IdempotencyRecord | None:
        return await self.session.get(IdempotencyRecord, (user_id, key))

    def add_record(self, record: IdempotencyRecord) -> None:
        self.session.add(record)

    async def add(self, booking: Booking) -> None:
        self.session.add(booking)
        await self.session.flush()

    async def find_by_id(self, booking_id: int, *, lock: bool = False) -> Booking | None:
        return await self.session.get(Booking, booking_id, with_for_update=lock)

    async def cancel_expired(self, lifetime: timedelta) -> int:
        statement = (
            update(Booking)
            .where(
                Booking.status == "pending",
                Booking.created_at <= func.now() - lifetime,
            )
            .values(status="cancelled")
        )
        result = await self.session.execute(statement)
        return result.rowcount

    async def count_active(self, user_id: int) -> int:
        query = select(func.count()).select_from(Booking).where(
            Booking.user_id == user_id,
            Booking.status.in_(ACTIVE_STATUSES),
            Booking.ends_at > func.now(),
        )
        return await self.session.scalar(query)

    async def overlaps(
        self, resource_id: int, starts_at: datetime, ends_at: datetime
    ) -> bool:
        query = select(Booking.id).where(
            Booking.resource_id == resource_id,
            Booking.status.in_(ACTIVE_STATUSES),
            Booking.starts_at < ends_at,
            Booking.ends_at > starts_at,
        )
        return await self.session.scalar(select(query.exists()))

    async def list_page(
        self,
        user_id: int,
        *,
        resource_id: int | None,
        status: BookingStatus | None,
        starts_from: datetime | None,
        starts_to: datetime | None,
        sort: str,
        limit: int,
        offset: int,
    ) -> tuple[list[Booking], int]:
        query = select(Booking).where(Booking.user_id == user_id)
        if resource_id is not None:
            query = query.where(Booking.resource_id == resource_id)
        if status is not None:
            query = query.where(Booking.status == status)
        if starts_from is not None:
            query = query.where(Booking.starts_at >= starts_from)
        if starts_to is not None:
            query = query.where(Booking.starts_at < starts_to)

        count = select(func.count()).select_from(query.subquery())
        total = await self.session.scalar(count)
        column = Booking.starts_at if sort.lstrip("-") == "starts_at" else Booking.created_at
        order = column.desc() if sort.startswith("-") else column.asc()
        page = query.order_by(order, Booking.id).offset(offset).limit(limit)
        bookings = await self.session.scalars(page)
        return list(bookings), total
