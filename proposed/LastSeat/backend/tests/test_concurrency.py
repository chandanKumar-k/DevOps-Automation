import asyncio
from uuid import uuid4
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker
from app.booking import cancel_booking, safe_book, safe_book_many, unsafe_book
from app.models import Booking, BookingStatus, Event, User, WaitingListEntry


pytestmark = pytest.mark.integration


async def _create_event_and_users(engine, count):
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        event = Event(id=uuid4(), title="Final seat", total_seats=1, available_seats=1)
        users = [
            User(id=uuid4(), email=f"user-{i}-{uuid4()}@test.local", name=f"User {i}", password_hash="test")
            for i in range(count)
        ]
        session.add_all([event, *users])
        await session.commit()
        return event.id, [user.id for user in users]


@pytest.mark.asyncio
async def test_safe_concurrency_allows_only_one_final_seat(postgres_engine):
    event_id, user_ids = await _create_event_and_users(postgres_engine, 50)
    session_factory = async_sessionmaker(postgres_engine, expire_on_commit=False)

    async def attempt(user_id):
        async with session_factory() as session:
            try:
                await safe_book(session, event_id, user_id, f"key-{uuid4()}")
                return "success"
            except LookupError as exc:
                return str(exc)

    results = await asyncio.gather(*(attempt(user_id) for user_id in user_ids))
    assert results.count("success") == 1
    assert results.count("WAITLISTED") == 49

    async with session_factory() as session:
        active = await session.scalars(
            select(Booking).where(
                Booking.event_id == event_id,
                Booking.status.in_([BookingStatus.RESERVED, BookingStatus.CONFIRMED]),
            )
        )
        assert len(active.all()) == 1
        event = await session.get(Event, event_id)
        assert event.available_seats == 0


@pytest.mark.asyncio
async def test_unsafe_concurrency_hits_database_constraint(postgres_engine, monkeypatch):
    # Force both unsafe sessions to read the final seat before either can commit.
    from sqlalchemy.ext.asyncio import AsyncSession
    event_id, user_ids = await _create_event_and_users(postgres_engine, 2)
    session_factory = async_sessionmaker(postgres_engine, expire_on_commit=False)
    barrier = asyncio.Barrier(2)
    original = AsyncSession.scalar

    async def read_together(session, *args, **kwargs):
        item = await original(session, *args, **kwargs)
        if isinstance(item, Event):
            await asyncio.wait_for(barrier.wait(), timeout=10)
        return item

    monkeypatch.setattr(AsyncSession, "scalar", read_together)

    async def attempt(user_id):
        async with session_factory() as session:
            try:
                await unsafe_book(session, event_id, user_id, f"key-{uuid4()}")
                return "success"
            except LookupError as exc:
                return str(exc)

    results = await asyncio.gather(*(attempt(user_id) for user_id in user_ids))
    assert sorted(results) == ["CONFLICT", "success"]
    async with session_factory() as session:
        bookings = (await session.scalars(select(Booking).where(Booking.event_id == event_id))).all()
        event = await session.get(Event, event_id)
        assert len(bookings) == 1
        assert event.available_seats == 0


@pytest.mark.asyncio
async def test_idempotency_key_returns_same_booking(postgres_engine):
    event_id, user_ids = await _create_event_and_users(postgres_engine, 1)
    session_factory = async_sessionmaker(postgres_engine, expire_on_commit=False)
    key = "repeat-request-123"
    async with session_factory() as first:
        first_booking = await safe_book(first, event_id, user_ids[0], key)
    async with session_factory() as second:
        second_booking = await safe_book(second, event_id, user_ids[0], key)
    assert first_booking.id == second_booking.id


@pytest.mark.asyncio
async def test_multiple_seats_are_reserved_together(postgres_engine):
    event_id, user_ids = await _create_event_and_users(postgres_engine, 1)
    session_factory = async_sessionmaker(postgres_engine, expire_on_commit=False)
    async with session_factory() as session:
        event = await session.get(Event, event_id)
        event.total_seats = 10
        event.available_seats = 10
        await session.commit()
    async with session_factory() as session:
        bookings = await safe_book_many(
            session,
            event_id,
            user_ids[0],
            "multiple-seats",
            [4, 7],
        )
    assert sorted(booking.seat_number for booking in bookings) == [4, 7]


@pytest.mark.asyncio
async def test_waiting_list_promotes_after_cancellation(postgres_engine):
    event_id, user_ids = await _create_event_and_users(postgres_engine, 2)
    session_factory = async_sessionmaker(postgres_engine, expire_on_commit=False)
    async with session_factory() as first:
        first_booking = await safe_book(first, event_id, user_ids[0], "first-seat")
    async with session_factory() as second:
        with pytest.raises(LookupError, match="WAITLISTED"):
            await safe_book(second, event_id, user_ids[1], "waitlisted")
    async with session_factory() as cancel:
        await cancel_booking(cancel, first_booking.id, user_ids[0])

    async with session_factory() as session:
        promoted = await session.scalar(
            select(Booking).where(
                Booking.event_id == event_id,
                Booking.user_id == user_ids[1],
                Booking.status == BookingStatus.CONFIRMED,
            )
        )
        assert promoted is not None
        assert await session.scalar(select(WaitingListEntry).where(WaitingListEntry.user_id == user_ids[1])) is None

@pytest.mark.asyncio
async def test_simultaneous_retries_return_same_booking(postgres_engine):
    event_id, users = await _create_event_and_users(postgres_engine, 1)
    factory = async_sessionmaker(postgres_engine, expire_on_commit=False)

    async def retry():
        async with factory() as session:
            return (await safe_book(session, event_id, users[0], "same-attempt")).id

    ids = await asyncio.gather(*(retry() for _ in range(8)))
    assert len(set(ids)) == 1


@pytest.mark.asyncio
async def test_promote_to_seat_that_was_released(postgres_engine):
    event_id, users = await _create_event_and_users(postgres_engine, 3)
    factory = async_sessionmaker(postgres_engine, expire_on_commit=False)
    async with factory() as session:
        event = await session.get(Event, event_id)
        event.total_seats = event.available_seats = 2
        await session.commit()
        await safe_book(session, event_id, users[0], "first-key", 1)
        with pytest.raises(LookupError, match="SEAT_TAKEN"):
            await safe_book(session, event_id, users[1], "taken-key", 1)
        await session.rollback()
        second = await safe_book(session, event_id, users[1], "second-key", 2)
        with pytest.raises(LookupError, match="WAITLISTED"):
            await safe_book(session, event_id, users[2], "wait-key", 2)
        await cancel_booking(session, second.id, users[1])
        promoted = await session.scalar(select(Booking).where(Booking.user_id == users[2]))
        assert promoted.status == BookingStatus.CONFIRMED
        assert promoted.seat_number == 2
