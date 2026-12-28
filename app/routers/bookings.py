from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Path, Query, Request, Response
from pydantic import AwareDatetime

from app.dependencies import BookingServiceDep
from app.schemas.bookings import (
    BookingList,
    BookingResponse,
    BookingStatus,
    CreateBookingRequest,
)
from app.schemas.errors import ErrorResponse

router = APIRouter(
    prefix="/bookings",
    tags=["bookings"],
    responses={401: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
BookingId = Annotated[int, Path(ge=1, le=2**63 - 1)]
owner_errors = {403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}}
transition_errors = {**owner_errors, 409: {"model": ErrorResponse}}


@router.get("", operation_id="listBookings", responses={400: {"model": ErrorResponse}})
async def list_bookings(
    service: BookingServiceDep,
    resource_id: Annotated[int | None, Query(ge=1, le=2**63 - 1)] = None,
    status: BookingStatus | None = None,
    starts_from: Annotated[AwareDatetime | None, Query(alias="from")] = None,
    starts_to: Annotated[AwareDatetime | None, Query(alias="to")] = None,
    sort: str = "starts_at",
    limit: Annotated[int, Query(ge=1)] = 20,
    offset: Annotated[int, Query(ge=0, le=2**63 - 1)] = 0,
) -> BookingList:
    return await service.list_bookings(
        resource_id=resource_id,
        status=status,
        starts_from=starts_from,
        starts_to=starts_to,
        sort=sort,
        limit=limit,
        offset=offset,
    )


@router.post(
    "",
    status_code=201,
    operation_id="createBooking",
    responses={
        201: {
            "headers": {
                "Location": {"schema": {"type": "string", "format": "uri-reference"}}
            }
        },
        400: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
async def create_booking(
    body: CreateBookingRequest,
    request: Request,
    response: Response,
    service: BookingServiceDep,
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
) -> BookingResponse:
    booking = await service.create(body, key)
    response.headers["Location"] = request.url_for(
        "get_booking", booking_id=booking.id
    ).path
    return booking


@router.get("/{booking_id}", operation_id="getBooking", responses=owner_errors)
async def get_booking(
    booking_id: BookingId, service: BookingServiceDep
) -> BookingResponse:
    return await service.get(booking_id)


@router.post(
    "/{booking_id}/confirm", operation_id="confirmBooking", responses=transition_errors
)
async def confirm_booking(
    booking_id: BookingId, service: BookingServiceDep
) -> BookingResponse:
    return await service.confirm(booking_id)


@router.post(
    "/{booking_id}/cancel", operation_id="cancelBooking", responses=transition_errors
)
async def cancel_booking(
    booking_id: BookingId, service: BookingServiceDep
) -> BookingResponse:
    return await service.cancel(booking_id)
