import asyncio

import pytest

from tests.conftest import assert_error_shape

pytestmark = pytest.mark.asyncio


async def test_catalog_and_custom_equipment(admin, alice):
    catalog = await alice.get("/equipment")
    assert catalog.status_code == 200
    assert {item["name"] for item in catalog.json()["data"]} == {
        "Проектор", "Доска", "ВКС", "Телевизор"
    }

    created = await admin.post("/equipment", json={"name": " Микрофон "})
    assert created.status_code == 201
    assert created.json()["name"] == "Микрофон"
    assert created.json() in (await alice.get("/equipment")).json()["data"]
    duplicate = await admin.post("/equipment", json={"name": "Микрофон"})
    assert duplicate.status_code == 409
    assert_error_shape(duplicate.json(), "EQUIPMENT_NAME_TAKEN")


async def test_equipment_permissions(anon, alice, admin, resource):
    path = f"/resources/{resource['id']}/equipment"
    assert (await anon.get("/equipment")).status_code == 401
    assert (await anon.get(path)).status_code == 401
    assert (await anon.get("/equipment/1/resources")).status_code == 401
    assert (await alice.post("/equipment", json={"name": "Микрофон"})).status_code == 403
    assert (await alice.post(path, json={"equipment_id": 1})).status_code == 403
    assert (await admin.post(path, json={"equipment_id": 1})).status_code == 201
    denied = await alice.delete(f"{path}/1")
    assert denied.status_code == 403
    assert_error_shape(denied.json(), "FORBIDDEN")
    assert (await alice.get(path)).json()["data"] == [{"id": 1, "name": "Проектор"}]


async def test_concurrent_duplicate_assignment(admin, resource):
    path = f"/resources/{resource['id']}/equipment"
    responses = await asyncio.gather(
        *(admin.post(path, json={"equipment_id": 1}) for _ in range(2))
    )
    assert sorted(response.status_code for response in responses) == [201, 409]
    conflict = next(response for response in responses if response.status_code == 409)
    assert_error_shape(conflict.json(), "EQUIPMENT_ALREADY_ASSIGNED")
    assert len((await admin.get(path)).json()["data"]) == 1


async def test_remove_assignment_keeps_catalog_and_other_equipment(admin, alice, resource):
    path = f"/resources/{resource['id']}/equipment"
    assert (await alice.get(path)).json() == {"data": []}
    for equipment_id in (1, 2):
        assigned = await admin.post(path, json={"equipment_id": equipment_id})
        assert assigned.status_code == 201
        assert assigned.json() == {
            "resource_id": resource["id"],
            "equipment_id": equipment_id,
        }

    removed = await admin.delete(f"{path}/1")
    assert removed.status_code == 204
    assert removed.content == b""
    assert (await admin.delete(f"{path}/1")).status_code == 404
    assert (await alice.get(path)).json()["data"] == [{"id": 2, "name": "Доска"}]
    assert (await alice.get("/equipment/1/resources")).json()["data"] == []
    assert {"id": 1, "name": "Проектор"} in (await alice.get("/equipment")).json()["data"]


async def test_filter_by_equipment_before_pagination(
    admin, alice, resource, inactive_resource
):
    extra = await admin.post("/resources", json={"name": "День", "capacity": 4})
    assert extra.status_code == 201
    for room in (resource, inactive_resource):
        path = f"/resources/{room['id']}/equipment"
        assert (await admin.post(path, json={"equipment_id": 3})).status_code == 201

    path = "/equipment/3/resources"
    page = (await alice.get(path, params={"limit": 1})).json()
    assert page["data"] == [resource]
    assert page["pagination"] == {"total": 2, "limit": 1, "offset": 0, "has_more": True}
    tail = (await alice.get(path, params={"limit": 1, "offset": 1})).json()
    assert tail["data"] == [inactive_resource]
    assert tail["pagination"]["has_more"] is False
    active = (await alice.get(path, params={"is_active": True})).json()
    assert active["data"] == [resource]
    assert active["pagination"]["total"] == 1
    assert (await alice.get("/resources")).json()["pagination"]["total"] == 3


async def test_unknown_equipment_or_room(admin, resource):
    path = f"/resources/{resource['id']}/equipment"
    for response in (
        await admin.post(path, json={"equipment_id": 999999}),
        await admin.post("/resources/999999/equipment", json={"equipment_id": 1}),
        await admin.get("/resources/999999/equipment"),
        await admin.get("/equipment/999999/resources"),
    ):
        assert response.status_code == 404
        assert_error_shape(response.json(), "NOT_FOUND")


async def test_invalid_equipment_input(admin, resource):
    path = f"/resources/{resource['id']}/equipment"
    for response in (
        await admin.post("/equipment", json={"name": "  "}),
        await admin.post("/equipment", json={"name": "A\x00B"}),
        await admin.post("/equipment", json={"name": "A" * 121}),
        await admin.post(path, json={"equipment_id": 0}),
        await admin.post(path, json={}),
        await admin.get("/equipment/0/resources"),
    ):
        assert response.status_code == 422
        assert_error_shape(response.json(), "VALIDATION_ERROR")
