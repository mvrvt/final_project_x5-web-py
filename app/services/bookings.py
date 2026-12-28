from datetime import datetime, timedelta, timezone
from hashlib import sha256
from uuid import UUID

from sqlalchemy.exc import IntegrityError

from app.domain_errors import (
    ConflictError,
    ForbiddenError,
    InvalidRequestError,
    NotFoundError,
    ValidationError,
)
from app.models import Booking, IdempotencyRecord
from app.repositories.bookings import BookingRepository
from app.repositories.resources import ResourceRepository
from app.schemas.bookings import (
    BookingList,
    BookingResponse,
    BookingStatus,
    CreateBookingRequest,
)
from app.schemas.pagination import Pagination
from app.services.calendar import WorkingCalendar
from app.services.expiration import PENDING_LIFETIME
from app.timezone import MSK

MAX_ACTIVE_BOOKINGS = 5


def validate_interval(body: CreateBookingRequest) -> None:
    start = body.starts_at
    duration = body.ends_at - start
    errors = []
    if start <= datetime.now(timezone.utc):
        errors.append(("starts_at", "Начало брони должно быть в будущем"))
    if start.minute % 15 or start.second or start.microsecond:
        errors.append(("starts_at", "Начало брони должно быть кратно 15 минутам"))
    if duration < timedelta(minutes=15):
        errors.append(("ends_at", "Минимальная длительность брони — 15 минут"))
    if duration > timedelta(hours=8):
        errors.append(("ends_at", "Максимальная длительность брони — 8 часов"))
    if errors:
        raise ValidationError(
            "Некорректный интервал бронирования",
            details=[
                {"field": field, "issue": "business_rule", "message": message}
                for field, message in errors
            ],
        )


class BookingService:
    def __init__(
        self,
        bookings: BookingRepository,
        resources: ResourceRepository,
        calendar: WorkingCalendar,
        user_id: int,
    ):
        self.bookings = bookings
        self.resources = resources
        self.calendar = calendar
        self.user_id = user_id

    async def _replay(self, key: UUID, request_hash: str) -> BookingResponse | None:
        record = await self.bookings.find_record(self.user_id, key)
        if record is None:
            return None
        if record.request_hash != request_hash:
            raise ConflictError(
                "Этот ключ уже использован для другого запроса",
                code="IDEMPOTENCY_MISMATCH",
            )
        return BookingResponse.model_validate(record.response_body)

    async def _check_resource(self, resource_id: int) -> None:
        resource = await self.resources.find_by_id(resource_id)
        if resource is None:
            raise NotFoundError("Переговорка не найдена")
        if not resource.is_active:
            raise ConflictError("Переговорка неактивна", code="RESOURCE_INACTIVE")

    async def create(self, body: CreateBookingRequest, key: UUID) -> BookingResponse:
        request_hash = sha256(body.model_dump_json().encode()).hexdigest()
        # Закрываем транзакцию до сетевого вызова календаря.
        async with self.bookings.session.begin():
            previous = await self._replay(key, request_hash)
            if previous is not None:
                return previous
            validate_interval(body)
            await self._check_resource(body.resource_id)

        working, stale = await self.calendar.check(body.starts_at.astimezone(MSK).date())
        if not working:
            raise ValidationError(
                "Бронировать можно только в рабочий день",
                code="NON_WORKING_DAY",
                details=[
                    {
                        "field": "starts_at",
                        "issue": "business_rule",
                        "message": "Выберите рабочий день",
                    }
                ],
            )

        try:
            async with self.bookings.session.begin():
                # Для одного сотрудника проверка лимита и запись идут последовательно.
                await self.bookings.lock_user(self.user_id)
                previous = await self._replay(key, request_hash)
                if previous is not None:
                    return previous
                validate_interval(body)
                await self._check_resource(body.resource_id)
                if await self.bookings.count_active(self.user_id) >= MAX_ACTIVE_BOOKINGS:
                    raise ConflictError(
                        "У вас уже пять активных броней", code="BOOKING_LIMIT_REACHED"
                    )
                if await self.bookings.overlaps(
                    body.resource_id, body.starts_at, body.ends_at
                ):
                    raise ConflictError("Это время уже занято", code="SLOT_TAKEN")

                booking = Booking(
                    **body.model_dump(),
                    user_id=self.user_id,
                    calendar_data_stale=stale,
                )
                await self.bookings.add(booking)
                response = BookingResponse.model_validate(booking)
                self.bookings.add_record(
                    IdempotencyRecord(
                        user_id=self.user_id,
                        key=key,
                        request_hash=request_hash,
                        booking_id=booking.id,
                        response_body=response.model_dump(mode="json"),
                    )
                )
                return response
        except IntegrityError as exc:
            # Два разных сотрудника могли одновременно увидеть свободную комнату.
            if getattr(exc.orig, "sqlstate", None) == "23P01":
                raise ConflictError("Это время уже занято", code="SLOT_TAKEN") from exc
            raise

    async def list_bookings(
        self,
        *,
        resource_id: int | None,
        status: BookingStatus | None,
        starts_from: datetime | None,
        starts_to: datetime | None,
        sort: str,
        limit: int,
        offset: int,
    ) -> BookingList:
        if sort not in ("starts_at", "-starts_at", "created_at", "-created_at"):
            raise InvalidRequestError("Недопустимое значение параметра sort")
        limit = min(limit, 100)
        bookings, total = await self.bookings.list_page(
            self.user_id,
            resource_id=resource_id,
            status=status,
            starts_from=starts_from,
            starts_to=starts_to,
            sort=sort,
            limit=limit,
            offset=offset,
        )
        return BookingList(
            data=[BookingResponse.model_validate(booking) for booking in bookings],
            pagination=Pagination.for_page(total, limit, offset),
        )

    async def _owned_booking(self, booking_id: int, *, lock: bool = False) -> Booking:
        booking = await self.bookings.find_by_id(booking_id, lock=lock)
        if booking is None:
            raise NotFoundError("Бронь не найдена")
        if booking.user_id != self.user_id:
            raise ForbiddenError("Операция доступна только владельцу брони")
        return booking

    async def get(self, booking_id: int) -> BookingResponse:
        return BookingResponse.model_validate(await self._owned_booking(booking_id))

    async def confirm(self, booking_id: int) -> BookingResponse:
        async with self.bookings.session.begin():
            booking = await self._owned_booking(booking_id, lock=True)
            if booking.status != "pending":
                raise ConflictError(
                    "Подтвердить можно только ожидающую бронь", code="INVALID_STATE"
                )
            # Между двумя проверками фоновой задачи срок уже мог истечь.
            if booking.created_at + PENDING_LIFETIME <= datetime.now(timezone.utc):
                raise ConflictError("Срок подтверждения истёк", code="INVALID_STATE")
            booking.status = "confirmed"
            return BookingResponse.model_validate(booking)

    async def cancel(self, booking_id: int) -> BookingResponse:
        async with self.bookings.session.begin():
            booking = await self._owned_booking(booking_id, lock=True)
            if booking.status == "cancelled":
                raise ConflictError("Бронь уже отменена", code="INVALID_STATE")
            booking.status = "cancelled"
            return BookingResponse.model_validate(booking)
