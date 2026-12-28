import asyncio
from datetime import date

import httpx
import pytest

from app.services.calendar import WorkingCalendar

pytestmark = pytest.mark.asyncio


async def test_concurrent_calendar_checks_share_one_successful_response():
    calls = []

    async def calendar(request):
        calls.append(request.url.path)
        await asyncio.sleep(0)
        return httpx.Response(200, text="1")

    async with httpx.AsyncClient(
        base_url="http://calendar", transport=httpx.MockTransport(calendar)
    ) as client:
        service = WorkingCalendar(client)
        day = date(2030, 1, 7)
        results = await asyncio.gather(*(service.check(day) for _ in range(5)))
        assert results == [(False, False)] * 5
        assert await service.check(day) == (False, False)
        assert calls == ["/20300107"]


@pytest.mark.parametrize("status_code, attempts", [(400, 1), (503, 3)])
async def test_calendar_retries_and_fallback(status_code, attempts):
    calls = 0

    def calendar(request):
        nonlocal calls
        calls += 1
        return httpx.Response(status_code)

    async with httpx.AsyncClient(
        base_url="http://calendar", transport=httpx.MockTransport(calendar)
    ) as client:
        service = WorkingCalendar(client)
        assert await service.check(date(2030, 1, 6)) == (False, True)
        assert calls == attempts
