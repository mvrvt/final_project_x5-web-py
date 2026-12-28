import asyncio
import random
from datetime import date

import httpx


class WorkingCalendar:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client
        self.cache: dict[date, bool] = {}
        self.locks: dict[date, asyncio.Lock] = {}

    async def check(self, day: date) -> tuple[bool, bool]:
        """Вернуть признак рабочего дня и признак использования запасного правила."""
        if day in self.cache:
            return self.cache[day], False

        # Параллельные запросы одной даты ждут один ответ календаря.
        async with self.locks.setdefault(day, asyncio.Lock()):
            if day in self.cache:
                return self.cache[day], False
            working = await self._fetch(day)
            if working is None:
                return day.weekday() < 5, True
            self.cache[day] = working
            return working, False

    async def _fetch(self, day: date) -> bool | None:
        for attempt in range(3):
            if attempt:
                await asyncio.sleep(0.1 * 2 ** (attempt - 1) + random.uniform(0, 0.05))
            try:
                response = await self.client.get(day.strftime("%Y%m%d"))
            except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError):
                continue
            except httpx.RequestError:
                return None
            if response.is_server_error:
                continue
            if response.is_success and response.text.strip() in ("0", "1"):
                return response.text.strip() == "0"
            return None
        return None
