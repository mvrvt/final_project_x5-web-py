from app.domain_errors import ConflictError, ForbiddenError, NotFoundError
from app.models import User
from app.repositories.equipment import EquipmentRepository
from app.schemas.equipment import EquipmentAssignment, EquipmentList, EquipmentResponse
from app.schemas.resources import ResourceList
from app.services.resources import ResourceService


class EquipmentService:
    def __init__(
        self, equipment: EquipmentRepository, resources: ResourceService, user: User
    ):
        self.equipment = equipment
        self.resources = resources
        self.user = user

    def _require_admin(self) -> None:
        if self.user.role != "admin":
            raise ForbiddenError("Управлять оборудованием может только администратор")

    async def list_equipment(self, resource_id: int | None = None) -> EquipmentList:
        if resource_id is not None:
            await self.resources.get(resource_id)
        items = await self.equipment.list_equipment(resource_id)
        return EquipmentList(data=[EquipmentResponse.model_validate(item) for item in items])

    async def create(self, name: str) -> EquipmentResponse:
        self._require_admin()
        async with self.equipment.session.begin():
            item = await self.equipment.create(name)
            if item is None:
                raise ConflictError(
                    "Оборудование с таким названием уже есть в каталоге",
                    code="EQUIPMENT_NAME_TAKEN",
                )
            return EquipmentResponse.model_validate(item)

    async def assign(self, resource_id: int, equipment_id: int) -> EquipmentAssignment:
        self._require_admin()
        async with self.equipment.session.begin():
            await self.resources.get(resource_id)
            if await self.equipment.find_by_id(equipment_id) is None:
                raise NotFoundError("Оборудование не найдено")
            if not await self.equipment.assign(resource_id, equipment_id):
                raise ConflictError(
                    "Это оборудование уже назначено переговорке",
                    code="EQUIPMENT_ALREADY_ASSIGNED",
                )
        return EquipmentAssignment(resource_id=resource_id, equipment_id=equipment_id)

    async def remove(self, resource_id: int, equipment_id: int) -> None:
        self._require_admin()
        async with self.equipment.session.begin():
            if not await self.equipment.remove(resource_id, equipment_id):
                raise NotFoundError("Оборудование не назначено этой переговорке")

    async def list_resources(
        self, equipment_id: int, is_active: bool | None, limit: int, offset: int
    ) -> ResourceList:
        if await self.equipment.find_by_id(equipment_id) is None:
            raise NotFoundError("Оборудование не найдено")
        return await self.resources.list_resources(
            is_active, limit, offset, equipment_id=equipment_id
        )
