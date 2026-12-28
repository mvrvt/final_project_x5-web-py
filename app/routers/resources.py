from datetime import date as Date
from typing import Annotated

from fastapi import APIRouter, Path, Query, Request, Response

from app.dependencies import ResourceServiceDep
from app.schemas.errors import ErrorResponse
from app.schemas.resources import (
    AvailabilityResponse,
    CreateResourceRequest,
    ResourceList,
    ResourceResponse,
)

router = APIRouter(
    prefix="/resources",
    tags=["resources"],
    responses={401: {"model": ErrorResponse}},
)
ResourceId = Annotated[int, Path(ge=1, le=2**63 - 1)]


@router.get(
    "",
    operation_id="listResources",
    responses={422: {"model": ErrorResponse}},
)
async def list_resources(
    service: ResourceServiceDep,
    is_active: bool | None = None,
    limit: Annotated[int, Query(ge=1)] = 20,
    offset: Annotated[int, Query(ge=0, le=2**63 - 1)] = 0,
) -> ResourceList:
    return await service.list_resources(is_active, limit, offset)


@router.post(
    "",
    status_code=201,
    operation_id="createResource",
    responses={
        201: {
            "headers": {
                "Location": {"schema": {"type": "string", "format": "uri-reference"}}
            }
        },
        403: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def create_resource(
    body: CreateResourceRequest,
    request: Request,
    response: Response,
    service: ResourceServiceDep,
) -> ResourceResponse:
    resource = await service.create(body)
    response.headers["Location"] = request.url_for(
        "get_resource", resource_id=resource.id
    ).path
    return resource


@router.get(
    "/{resource_id}",
    operation_id="getResource",
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def get_resource(
    resource_id: ResourceId, service: ResourceServiceDep
) -> ResourceResponse:
    return await service.get(resource_id)


@router.get(
    "/{resource_id}/availability",
    operation_id="getResourceAvailability",
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def get_resource_availability(
    resource_id: ResourceId, date: Date, service: ResourceServiceDep
) -> AvailabilityResponse:
    return await service.availability(resource_id, date)
