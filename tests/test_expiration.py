import asyncio

import pytest

from tests.conftest import assert_error_shape, idem, slot

pytestmark = pytest.mark.asyncio


async def test_worker_releases_only_expired_pending_bookings(alice, bob, resource, test_db):
    room_id = resource["id"]
    bookings = []
    for hour in (9, 10, 11):
        response = await alice.post("/bookings", json=slot(room_id, hour), headers=idem())
        assert response.status_code == 201
        bookings.append(response.json()["id"])

    expired, confirmed, fresh = bookings
    assert (await alice.post(f"/bookings/{confirmed}/confirm")).status_code == 200
    await test_db.execute(
        """
        UPDATE bookings
        SET created_at = now() - CASE WHEN id = $1 THEN interval '14 minutes'
                                      ELSE interval '15 minutes' END
        WHERE id = ANY($2::bigint[])
        """,
        fresh,
        bookings,
    )

    async with asyncio.timeout(12):
        while True:
            response = await alice.get(f"/bookings/{expired}")
            assert response.status_code == 200
            if response.json()["status"] == "cancelled":
                break
            await asyncio.sleep(0.2)

    assert (await alice.get(f"/bookings/{confirmed}")).json()["status"] == "confirmed"
    assert (await alice.get(f"/bookings/{fresh}")).json()["status"] == "pending"
    late = await alice.post(f"/bookings/{expired}/confirm")
    assert late.status_code == 409
    assert_error_shape(late.json(), "INVALID_STATE")

    reused = await bob.post("/bookings", json=slot(room_id, 9), headers=idem())
    assert reused.status_code == 201


async def test_worker_stops_on_shutdown(monkeypatch):
    from app.services import expiration

    started = asyncio.Event()
    stopped = asyncio.Event()

    async def check():
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    monkeypatch.setattr(expiration, "cancel_expired_bookings", check)
    async with asyncio.timeout(2):
        async with expiration.expiration_worker():
            await started.wait()
        assert stopped.is_set()
