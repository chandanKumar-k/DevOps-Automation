import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.mark.asyncio
async def test_agent_greeting():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/agent/chat", json={"message": "hello"})
    assert response.status_code == 200
    body = response.json()
    assert "Hello" in body["reply"]
    assert body["source"] == "local-rules"


@pytest.mark.asyncio
async def test_agent_navigation_task():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/agent/chat",
            json={"message": "open seat selection"},
        )
    assert response.status_code == 200
    body = response.json()
    assert body["action"] == "navigate"
    assert body["target"] == "seats"


@pytest.mark.asyncio
async def test_agent_rejects_private_url():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/agent/chat",
            json={"message": "fetch information from http://localhost:8001/api/health"},
        )
    assert response.status_code == 200
    assert "not allowed" in response.json()["reply"]


@pytest.mark.asyncio
async def test_agent_answers_seat_selection_doubt():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/agent/chat",
            json={"message": "why is it not selecting the seats except the first one"},
        )
    assert response.status_code == 200
    body = response.json()
    assert "seat-map issue" in body["reply"]
    assert body["target"] == "seats"


@pytest.mark.asyncio
async def test_agent_answers_multiple_seat_doubt():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/agent/chat",
            json={"message": "why isn't it selecting more than one seat"},
        )
    assert response.status_code == 200
    body = response.json()
    assert "select multiple seats" in body["reply"]
    assert "Invalid or expired token" in body["reply"]
