"""Run each integration test in an isolated schema on a dedicated database."""
import os
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app.models import Base


@pytest.fixture
async def postgres_engine():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        if os.getenv("CI"):
            pytest.fail("CI requires a PostgreSQL TEST_DATABASE_URL")
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL tests locally")
    target = make_url(url)
    if target.drivername != "postgresql+asyncpg" or not (target.database or "").endswith("_test"):
        pytest.fail("Use a dedicated PostgreSQL database ending in _test")
    if os.getenv("DATABASE_URL") and target.database == make_url(os.environ["DATABASE_URL"]).database:
        pytest.fail("The integration database must be separate from the application database")

    schema = f"test_{uuid4().hex}"
    engine = create_async_engine(url, connect_args={"server_settings": {"search_path": schema}})
    try:
        async with engine.begin() as connection:
            await connection.execute(text(f"CREATE SCHEMA {schema}"))
            await connection.run_sync(Base.metadata.create_all)
        try:
            yield engine
        finally:
            async with engine.begin() as connection:
                await connection.execute(text(f"DROP SCHEMA {schema} CASCADE"))
    finally:
        await engine.dispose()
