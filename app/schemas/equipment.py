from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class CreateEquipmentRequest(BaseModel):
    name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
    ]


class AssignEquipmentRequest(BaseModel):
    equipment_id: int = Field(strict=True, ge=1, le=2**63 - 1)


class EquipmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class EquipmentList(BaseModel):
    data: list[EquipmentResponse]


class EquipmentAssignment(BaseModel):
    resource_id: int
    equipment_id: int
