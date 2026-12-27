import asyncio
import time
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.booking import safe_book, unsafe_book
from app.db import SessionLocal, get_session
from app.models import Event, User
from app.schemas import SimulatorRequest


router = APIRouter(prefix="/api/simulator", tags=["simulator"])


async def _run_one(event_id, user_id, key, mode):
    started = time.perf_counter()
    async with SessionLocal() as session:
        try:
            if mode == "safe":
                booking = await safe_book(session, event_id, user_id, key)
            else:
                booking = await unsafe_book(session, event_id, user_id, key)
            return {"result": "success", "latency_ms": (time.perf_counter() - started) * 1000, "booking_id": str(booking.id)}
        except LookupError as exc:
            reason = str(exc)
            return {
                "result": "waitlisted" if reason == "WAITLISTED" else "rejected",
                "reason": reason,
                "latency_ms": (time.perf_counter() - started) * 1000,
            }
        except Exception as exc:
            return {
                "result": "conflict",
                "reason": type(exc).__name__,
                "latency_ms": (time.perf_counter() - started) * 1000,
            }


@router.post("/run")
async def run_simulation(payload: SimulatorRequest, session: AsyncSession = Depends(get_session)):
    event = await session.get(Event, payload.event_id)
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Event not found")
    event.available_seats = 1
    users = [
        User(
            id=uuid4(),
            email=f"sim-{uuid4()}@example.test",
            name=f"Concurrent User {i + 1}",
            password_hash="not-used-for-simulation",
        )
        for i in range(payload.concurrency)
    ]
    session.add_all(users)
    await session.commit()
    await session.execute(update(Event).where(Event.id == payload.event_id).values(available_seats=1))
    await session.commit()

    started = time.perf_counter()
    tasks = [
        _run_one(payload.event_id, user.id, f"sim-{payload.mode}-{uuid4()}", payload.mode)
        for user in users
    ]
    results = await asyncio.gather(*tasks)
    elapsed = time.perf_counter() - started
    latencies = [item["latency_ms"] for item in results]
    sorted_latencies = sorted(latencies)
    p95 = sorted_latencies[max(0, int(len(sorted_latencies) * 0.95) - 1)]
    success = sum(item["result"] == "success" for item in results)
    rejected = sum(item["result"] in {"rejected", "waitlisted"} for item in results)
    conflicts = sum(item["result"] == "conflict" for item in results)
    event = await session.get(Event, payload.event_id)
    return {
        "mode": payload.mode,
        "concurrency": payload.concurrency,
        "duration_seconds": round(elapsed, 4),
        "throughput_rps": round(payload.concurrency / elapsed, 2),
        "average_latency_ms": round(sum(latencies) / len(latencies), 2),
        "p95_latency_ms": round(p95, 2),
        "successful": success,
        "rejected": rejected,
        "database_conflicts": conflicts,
        "error_rate": round((rejected + conflicts) / payload.concurrency, 4),
        "duplicate_bookings": max(0, success - 1),
        "available_seats": event.available_seats if event else None,
        "replay": results if payload.replay else [],
    }
