from datetime import datetime

import pytest

from tests.conftest import MSK, assert_error_shape

pytestmark = pytest.mark.asyncio


async def test_admin_creates_room_and_employee_can_read_it(admin, bob):
    response = await admin.post("/resources", json={"name": "Утро", "capacity": 8})
    assert response.status_code == 201
    room = response.json()
    assert set(room) == {"id", "name", "capacity", "is_active", "created_at"}
    assert room["is_active"] is True
    assert response.headers["Location"] == f"/api/v1/resources/{room['id']}"

    fetched = await bob.get(f"/resources/{room['id']}")
    assert fetched.status_code == 200
    assert fetched.json() == room


async def test_resources_require_authentication(anon):
    for path in ("/resources", "/resources/1", "/resources/1/availability?date=2030-01-07"):
        response = await anon.get(path)
        assert response.status_code == 401
        assert_error_shape(response.json(), "UNAUTHORIZED")

    response = await anon.post("/resources", json={"name": "Утро", "capacity": 8})
    assert response.status_code == 401
    assert_error_shape(response.json(), "UNAUTHORIZED")


async def test_list_filter_and_pagination(alice, resource, inactive_resource):
    response = await alice.get("/resources", params={"is_active": False, "limit": 1})
    assert response.status_code == 200
    page = response.json()
    assert page["data"][0]["is_active"] is False
    total = page["pagination"]["total"]
    assert page["pagination"] == {
        "total": total,
        "limit": 1,
        "offset": 0,
        "has_more": total > 1,
    }

    last = await alice.get(
        "/resources", params={"is_active": False, "offset": total - 1}
    )
    assert last.json()["data"] == [inactive_resource]
    assert last.json()["pagination"]["has_more"] is False

    empty = await alice.get("/resources", params={"is_active": False, "offset": total})
    assert empty.json()["data"] == []
    assert empty.json()["pagination"]["total"] == total

    all_rooms = await alice.get("/resources", params={"limit": 999})
    assert all_rooms.json()["pagination"]["limit"] == 100
    assert all_rooms.json()["pagination"]["total"] > total


@pytest.mark.parametrize(
    "payload",
    [
        {"name": "", "capacity": 1},
        {"name": "A" * 121, "capacity": 1},
        {"name": "A", "capacity": 0},
        {"name": "A", "capacity": 501},
    ],
)
async def test_invalid_resource_data(admin, payload):
    response = await admin.post("/resources", json=payload)
    assert response.status_code == 422
    assert_error_shape(response.json(), "VALIDATION_ERROR")


async def test_availability_for_empty_and_inactive_rooms(alice, resource, inactive_resource):
    for room in (resource, inactive_resource):
        response = await alice.get(
            f"/resources/{room['id']}/availability", params={"date": "2030-01-07"}
        )
        assert response.status_code == 200
        body = response.json()
        assert body["resource_id"] == room["id"]
        assert body["date"] == "2030-01-07"
        if not room["is_active"]:
            assert body["slots"] == []
            continue

        (slot,) = body["slots"]
        start = datetime.fromisoformat(slot["starts_at"])
        end = datetime.fromisoformat(slot["ends_at"])
        assert start == datetime(2030, 1, 7, tzinfo=MSK)
        assert end == datetime(2030, 1, 8, tzinfo=MSK)
