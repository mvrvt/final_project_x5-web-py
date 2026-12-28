from typing import Annotated

from fastapi import APIRouter, Path, Query, Response

from app.dependencies import EquipmentServiceDep
from app.schemas.equipment import (
    AssignEquipmentRequest,
    CreateEquipmentRequest,
    EquipmentAssignment,
    EquipmentList,
    EquipmentResponse,
)
from app.schemas.errors import ErrorResponse
from app.schemas.resources import ResourceList

router = APIRouter(
    tags=["equipment"],
    responses={401: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
EquipmentId = Annotated[int, Path(ge=1, le=2**63 - 1)]
ResourceId = Annotated[int, Path(ge=1, le=2**63 - 1)]
not_found = {404: {"model": ErrorResponse}}
admin_errors = {403: {"model": ErrorResponse}, 409: {"model": ErrorResponse}}


@router.get("/equipment", operation_id="listEquipment")
async def list_equipment(service: EquipmentServiceDep) -> EquipmentList:
    return await service.list_equipment()


@router.post(
    "/equipment",
    operation_id="createEquipment",
    status_code=201,
    responses=admin_errors,
)
async def create_equipment(
    body: CreateEquipmentRequest, service: EquipmentServiceDep
) -> EquipmentResponse:
    return await service.create(body.name)


@router.get(
    "/resources/{resource_id}/equipment",
    operation_id="listResourceEquipment",
    responses=not_found,
)
async def list_resource_equipment(
    resource_id: ResourceId, service: EquipmentServiceDep
) -> EquipmentList:
    return await service.list_equipment(resource_id)


@router.post(
    "/resources/{resource_id}/equipment",
    operation_id="assignEquipment",
    status_code=201,
    responses={**admin_errors, **not_found},
)
async def assign_equipment(
    resource_id: ResourceId, body: AssignEquipmentRequest, service: EquipmentServiceDep
) -> EquipmentAssignment:
    return await service.assign(resource_id, body.equipment_id)


@router.delete(
    "/resources/{resource_id}/equipment/{equipment_id}",
    operation_id="removeEquipment",
    status_code=204,
    responses={403: {"model": ErrorResponse}, **not_found},
)
async def remove_equipment(
    resource_id: ResourceId, equipment_id: EquipmentId, service: EquipmentServiceDep
) -> Response:
    await service.remove(resource_id, equipment_id)
    return Response(status_code=204)


@router.get(
    "/equipment/{equipment_id}/resources",
    operation_id="listResourcesByEquipment",
    responses=not_found,
)
async def list_resources_by_equipment(
    equipment_id: EquipmentId,
    service: EquipmentServiceDep,
    is_active: bool | None = None,
    limit: Annotated[int, Query(ge=1)] = 20,
    offset: Annotated[int, Query(ge=0, le=2**63 - 1)] = 0,
) -> ResourceList:
    return await service.list_resources(equipment_id, is_active, limit, offset)
