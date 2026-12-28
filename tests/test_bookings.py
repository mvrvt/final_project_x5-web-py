import asyncio

import pytest

from tests.conftest import assert_error_shape, idem, slot

pytestmark = pytest.mark.asyncio


async def test_replay_after_cancel_returns_original_response(alice, booking_payload):
    key = idem()
    first = await alice.post("/bookings", json=booking_payload, headers=key)
    assert first.status_code == 201
    path = f"/bookings/{first.json()['id']}"
    assert (await alice.post(f"{path}/cancel")).status_code == 200

    replay = await alice.post("/bookings", json=booking_payload, headers=key)
    assert replay.status_code == 201
    assert replay.json() == first.json()
    assert replay.headers["Location"] == first.headers["Location"]
    assert (await alice.get(path)).json()["status"] == "cancelled"


async def test_booking_is_private(alice, bob, booking_payload):
    created = await alice.post("/bookings", json=booking_payload, headers=idem())
    assert created.status_code == 201
    path = f"/bookings/{created.json()['id']}"
    try:
        for response in (await bob.get(path), await bob.post(f"{path}/confirm")):
            assert response.status_code == 403
            assert_error_shape(response.json(), "FORBIDDEN")
        listing = await bob.get(
            "/bookings", params={"resource_id": booking_payload["resource_id"]}
        )
        assert listing.json()["data"] == []
    finally:
        await alice.post(f"{path}/cancel")


async def test_concurrent_requests_with_same_key_create_one_booking(alice, booking_payload):
    key = idem()
    responses = await asyncio.gather(
        *(alice.post("/bookings", json=booking_payload, headers=key) for _ in range(3))
    )
    assert all(response.status_code == 201 for response in responses)
    first = responses[0].json()
    try:
        assert all(response.json() == first for response in responses)
        listing = await alice.get(
            "/bookings", params={"resource_id": first["resource_id"]}
        )
        assert listing.json()["pagination"]["total"] == 1
    finally:
        await alice.post(f"/bookings/{first['id']}/cancel")


async def test_concurrent_limit_is_per_employee(bob, resource):
    responses = await asyncio.gather(
        *(
            bob.post("/bookings", json=slot(resource["id"], hour=hour), headers=idem())
            for hour in range(9, 15)
        )
    )
    created = [response.json() for response in responses if response.status_code == 201]
    try:
        assert len(created) == 5
        (rejected,) = [response for response in responses if response.status_code != 201]
        assert rejected.status_code == 409
        assert_error_shape(rejected.json(), "BOOKING_LIMIT_REACHED")
    finally:
        for booking in created:
            await bob.post(f"/bookings/{booking['id']}/cancel")


async def test_date_filter_and_sort(alice, resource):
    created = []
    try:
        for hour in (11, 9, 10):
            response = await alice.post(
                "/bookings", json=slot(resource["id"], hour=hour), headers=idem()
            )
            assert response.status_code == 201
            created.append(response.json())

        response = await alice.get(
            "/bookings",
            params={
                "resource_id": resource["id"],
                "from": created[1]["starts_at"],
                "to": created[0]["starts_at"],
                "sort": "-starts_at",
            },
        )
        assert response.status_code == 200
        assert response.json()["data"] == [created[2], created[1]]
    finally:
        for booking in created:
            await alice.post(f"/bookings/{booking['id']}/cancel")
