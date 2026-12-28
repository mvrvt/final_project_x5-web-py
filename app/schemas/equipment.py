from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.types import reject_null_byte


class CreateEquipmentRequest(BaseModel):
    name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=120),
        AfterValidator(reject_null_byte),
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
