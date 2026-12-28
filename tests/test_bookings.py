import asyncio
from datetime import datetime, timezone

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


async def test_past_confirmed_bookings_do_not_count_towards_limit(
    alice, resource, test_db
):
    await test_db.execute(
        """
        INSERT INTO bookings (resource_id, user_id, starts_at, ends_at, status)
        SELECT $1, users.id, now() - n * interval '1 day',
               now() - n * interval '1 day' + interval '1 hour', 'confirmed'
        FROM users CROSS JOIN generate_series(1, 5) AS n
        WHERE users.username = 'alice'
        """,
        resource["id"],
    )
    response = await alice.post("/bookings", json=slot(resource["id"]), headers=idem())
    assert response.status_code == 201


async def test_same_interval_in_different_timezones_replays_original(alice, booking_payload):
    key = idem()
    created = await alice.post("/bookings", json=booking_payload, headers=key)
    assert created.status_code == 201
    utc_payload = dict(booking_payload)
    for field in ("starts_at", "ends_at"):
        value = datetime.fromisoformat(booking_payload[field])
        utc_payload[field] = value.astimezone(timezone.utc).isoformat()
    repeated = await alice.post("/bookings", json=utc_payload, headers=key)
    assert repeated.status_code == 201
    assert repeated.json() == created.json()


async def test_malformed_json_and_null_bytes(alice, booking_payload):
    response = await alice.post(
        "/bookings",
        content=b"{",
        headers={**idem(), "Content-Type": "application/json"},
    )
    assert response.status_code == 400
    assert_error_shape(response.json(), "INVALID_REQUEST")

    payload = {**booking_payload, "comment": "bad\x00text"}
    response = await alice.post("/bookings", json=payload, headers=idem())
    assert response.status_code == 422
    assert_error_shape(response.json(), "VALIDATION_ERROR")
