import asyncio
from pathlib import Path
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.booking import release_expired
from app.config import get_settings
from app.db import SessionLocal, engine
from app.events import event_bus
from app.routes import agent, auth, bookings, events, ml, simulator, ws
from app.models import Base


async def expire_reservations() -> None:
    while True:
        await asyncio.sleep(60)
        async with SessionLocal() as session:
            await release_expired(session)


async def ensure_sqlite_schema() -> None:
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        columns = (await connection.exec_driver_sql("PRAGMA table_info(bookings)")).fetchall()
        if "seat_number" not in {column[1] for column in columns}:
            await connection.exec_driver_sql(
                "ALTER TABLE bookings ADD COLUMN seat_number INTEGER NOT NULL DEFAULT 1"
            )
        await connection.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_active_booking_event_seat "
            "ON bookings(event_id, seat_number) "
            "WHERE status IN ('RESERVED', 'CONFIRMED')"
        )
        await connection.exec_driver_sql(
            "DROP INDEX IF EXISTS uq_active_booking_event_user"
        )


@asynccontextmanager
async def lifespan(_: FastAPI):
    if get_settings().database_url.startswith("sqlite"):
        await ensure_sqlite_schema()
    await event_bus.start()
    task = asyncio.create_task(expire_reservations())
    yield
    task.cancel()
    await event_bus.stop()


app = FastAPI(
    title="LastSeat – Concurrent Booking Engine",
    description="Real-time concurrent seat booking with PostgreSQL locking and Redis event distribution.",
    version="1.0.0",
    lifespan=lifespan,
)
settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth.router)
app.include_router(agent.router)
app.include_router(events.router)
app.include_router(bookings.router)
app.include_router(simulator.router)
app.include_router(ml.router)
app.include_router(ws.router)


@app.get("/api/health")
async def health():
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1 FROM events LIMIT 1"))
    database = "sqlite" if get_settings().database_url.startswith("sqlite") else "postgresql"
    return {"status": "ok", "database": database, "redis": "optional"}


# Register the UI last so API routes and the live WebSocket keep precedence.
dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True), name="web")
