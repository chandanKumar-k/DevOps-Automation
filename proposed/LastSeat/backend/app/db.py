from collections.abc import AsyncIterator
from sqlalchemy import event as sqlalchemy_event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from app.config import get_settings


settings = get_settings()
if settings.database_url.startswith("sqlite"):
    engine = create_async_engine(settings.database_url, connect_args={"check_same_thread": False})
else:
    engine = create_async_engine(settings.database_url, pool_pre_ping=True, pool_size=20, max_overflow=40)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


if settings.database_url.startswith("sqlite"):
    @sqlalchemy_event.listens_for(engine.sync_engine, "connect")
    def enable_sqlite_foreign_keys(dbapi_connection, _) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session
