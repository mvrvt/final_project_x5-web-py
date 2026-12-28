from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import SessionFactory, get_session
from app.domain_errors import AuthenticationError
from app.models import User
from app.repositories.bookings import BookingRepository
from app.repositories.equipment import EquipmentRepository
from app.repositories.resources import ResourceRepository
from app.repositories.users import UserRepository
from app.services.auth import AuthService
from app.services.bookings import BookingService
from app.services.equipment import EquipmentService
from app.services.resources import ResourceService


async def get_auth_session() -> AsyncIterator[AsyncSession]:
    # Чтение пользователя выполняется отдельно от транзакции бронирования.
    async with SessionFactory() as session:
        yield session


def get_auth_service(
    session: Annotated[AsyncSession, Depends(get_auth_session)],
) -> AuthService:
    return AuthService(UserRepository(session))


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
bearer_scheme = HTTPBearer(auto_error=False, scheme_name="bearerAuth")


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    auth_service: AuthServiceDep,
) -> User:
    if credentials is None:
        raise AuthenticationError("Необходима аутентификация")
    return await auth_service.authenticate(credentials.credentials)


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_resource_service(
    user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ResourceService:
    return ResourceService(ResourceRepository(session), user)


ResourceServiceDep = Annotated[ResourceService, Depends(get_resource_service)]


def get_equipment_service(
    user: CurrentUser,
    resources: ResourceServiceDep,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> EquipmentService:
    return EquipmentService(EquipmentRepository(session), resources, user)


EquipmentServiceDep = Annotated[EquipmentService, Depends(get_equipment_service)]


def get_booking_service(
    request: Request,
    user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> BookingService:
    return BookingService(
        BookingRepository(session),
        ResourceRepository(session),
        request.app.state.calendar,
        user.id,
    )


BookingServiceDep = Annotated[BookingService, Depends(get_booking_service)]
