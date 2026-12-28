import asyncio

import pytest

from tests.conftest import assert_error_shape

pytestmark = pytest.mark.asyncio


async def test_wrong_password_returns_contract_error(anon):
    response = await anon.post("/auth/token", json={"username": "alice", "password": "wrong"})
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert_error_shape(response.json(), "UNAUTHORIZED")


async def test_parallel_requests_release_auth_connections(alice):
    async with asyncio.timeout(10):
        responses = await asyncio.gather(*(alice.get("/resources") for _ in range(24)))
    assert all(response.status_code == 200 for response in responses)
