import pytest
from httpx import ASGITransport, AsyncClient
from app.main import app


@pytest.mark.asyncio
async def test_ml_response_is_labelled_synthetic():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/ml/demand")
    assert response.status_code == 200
    body = response.json()
    assert body["synthetic"] is True
    assert body["data_source"] == "synthetic"
    assert "model_mae" in body["metrics"]
    assert "baseline_mae" in body["metrics"]
