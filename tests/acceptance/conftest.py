"""Helpers imported by the supplied acceptance tests via .conftest."""

import pytest_asyncio

from tests.conftest import MSK, assert_error_shape, idem, next_working_day, slot

__all__ = ["MSK", "assert_error_shape", "idem", "next_working_day", "slot"]


def pytest_collection_modifyitems(items):
    # Проверяем отказ календаря до первого успешного ответа для той же даты.
    items.sort(key=lambda item: "calendar" not in item.fixturenames)


@pytest_asyncio.fixture
async def alice(alice, request):
    # При прямом запуске приёмочных тестов очищаем только созданные ими брони.
    if request.config.pluginmanager.hasplugin("tests.isolation"):
        yield alice
        return

    created = set()

    async def remember_booking(response):
        if response.status_code == 201 and response.request.url.path.endswith("/bookings"):
            created.add(response.headers["Location"].rsplit("/", 1)[-1])

    alice.event_hooks["response"].append(remember_booking)
    try:
        yield alice
    finally:
        alice.event_hooks["response"].remove(remember_booking)
        for booking_id in created:
            result = await alice.post(f"/bookings/{booking_id}/cancel")
            if result.status_code != 409:
                result.raise_for_status()
