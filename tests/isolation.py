"""Плагин pytest для временной базы, которую создаёт tests/run.sh."""

import os

import asyncpg
import pytest
import pytest_asyncio


def pytest_collection_modifyitems(items):
    # Сценариям отказа нужен холодный кэш. Запасные ответы в кэш не попадают.
    items.sort(key=lambda item: "calendar" not in item.fixturenames)


@pytest_asyncio.fixture(autouse=True)
async def test_db():
    if os.environ.get("POSTGRES_DB") != "booking_test":
        pytest.fail("Запустите тесты через bash tests/run.sh")

    connection = await asyncpg.connect(
        host="db",
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        database="booking_test",
    )
    try:
        # Сохраняем исходный каталог, созданный миграцией.
        catalog_ids = await connection.fetchval("SELECT array_agg(id) FROM equipment")
        await connection.execute(
            "TRUNCATE idempotency_records, bookings, resource_equipment, resources "
            "RESTART IDENTITY"
        )
        try:
            yield connection
        finally:
            await connection.execute("DELETE FROM resource_equipment")
            await connection.execute(
                "DELETE FROM equipment WHERE id <> ALL($1::bigint[])", catalog_ids
            )
    finally:
        await connection.close()
