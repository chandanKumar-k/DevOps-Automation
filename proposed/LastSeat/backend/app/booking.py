import asyncio
from uuid import UUID, uuid4
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import Booking, BookingStatus, Event, WaitingListEntry


async def safe_book(
    session: AsyncSession,
    event_id: UUID,
    user_id: UUID,
    idempotency_key: str,
    seat_number: int = 1,
) -> Booking:
    return (await safe_book_many(session, event_id, user_id, idempotency_key, [seat_number]))[0]


async def safe_book_many(
    session: AsyncSession,
    event_id: UUID,
    user_id: UUID,
    idempotency_key: str,
    seat_numbers: list[int],
) -> list[Booking]:
    if not seat_numbers:
        raise LookupError("NO_SEATS")
    if len(set(seat_numbers)) != len(seat_numbers):
        raise LookupError("DUPLICATE_SEATS")

    # Check retries under the event lock so simultaneous requests see the first booking.
    event = await session.scalar(select(Event).where(Event.id == event_id).with_for_update())
    if event is None:
        raise LookupError("Event not found")

    requested: list[Booking] = []
    new_seats: list[int] = []
    for seat_number in seat_numbers:
        key = f"{idempotency_key[:100]}-{seat_number}"
        existing = await session.scalar(
            select(Booking).where(
                Booking.event_id == event_id,
                Booking.user_id == user_id,
                Booking.idempotency_key == key,
            )
        )
        if existing:
            requested.append(existing)
        else:
            new_seats.append(seat_number)

    if not new_seats:
        return requested

    if event.available_seats < len(new_seats):
        waitlist = await session.scalar(
            select(WaitingListEntry).where(
                WaitingListEntry.event_id == event_id,
                WaitingListEntry.user_id == user_id,
            )
        )
        if not waitlist:
            position = await session.scalar(
                select(WaitingListEntry.position)
                .where(WaitingListEntry.event_id == event_id)
                .order_by(WaitingListEntry.position.desc())
                .limit(1)
            )
            session.add(WaitingListEntry(event_id=event_id, user_id=user_id, position=(position or 0) + 1))
        await session.commit()
        raise LookupError("WAITLISTED")

    seat_taken = (
        await session.scalars(
            select(Booking.seat_number).where(
                Booking.event_id == event_id,
                Booking.seat_number.in_(new_seats),
                Booking.status.in_([BookingStatus.RESERVED, BookingStatus.CONFIRMED]),
            )
        )
    ).all()
    if seat_taken:
        raise LookupError("SEAT_TAKEN")

    event.available_seats -= len(new_seats)
    created: list[Booking] = []
    for seat_number in new_seats:
        booking = Booking(
            event_id=event_id,
            user_id=user_id,
            status=BookingStatus.RESERVED,
            idempotency_key=f"{idempotency_key[:100]}-{seat_number}",
            seat_number=seat_number,
            expires_at=None,
        )
        session.add(booking)
        created.append(booking)
    await session.commit()
    return requested + created


async def unsafe_book(
    session: AsyncSession,
    event_id: UUID,
    user_id: UUID,
    idempotency_key: str,
    seat_number: int = 1,
) -> Booking:
    event = await session.scalar(select(Event).where(Event.id == event_id))
    if event is None:
        raise LookupError("Event not found")
    await asyncio.sleep(0.025)
    if event.available_seats <= 0:
        raise LookupError("SOLD_OUT")
    event.available_seats -= 1
    booking = Booking(
        event_id=event_id,
        user_id=user_id,
        status=BookingStatus.RESERVED,
        idempotency_key=idempotency_key,
        seat_number=seat_number,
        expires_at=None,
    )
    session.add(booking)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise LookupError("CONFLICT") from exc
    return booking


async def cancel_booking(session: AsyncSession, booking_id: UUID, user_id: UUID) -> Booking:
    booking = await session.scalar(
        select(Booking).where(Booking.id == booking_id, Booking.user_id == user_id).with_for_update()
    )
    if booking is None:
        raise LookupError("Booking not found")
    if booking.status == BookingStatus.CANCELLED:
        await session.delete(booking)
        await session.commit()
        return booking
    booking.status = BookingStatus.CANCELLED
    event = await session.scalar(select(Event).where(Event.id == booking.event_id).with_for_update())
    assert event
    await _promote_or_release(session, event, booking.seat_number)
    await session.delete(booking)
    await session.commit()
    return booking


async def _promote_or_release(session: AsyncSession, event: Event, seat_number: int) -> None:
    waiting = await session.scalar(
        select(WaitingListEntry)
        .where(WaitingListEntry.event_id == event.id)
        .order_by(WaitingListEntry.position)
        .limit(1)
        .with_for_update()
    )
    if waiting:
        session.add(
            Booking(
                event_id=event.id,
                user_id=waiting.user_id,
                seat_number=seat_number,
                status=BookingStatus.CONFIRMED,
                idempotency_key=f"promoted-{uuid4()}",
                expires_at=None,
            )
        )
        await session.delete(waiting)
    else:
        event.available_seats += 1


async def release_expired(session: AsyncSession) -> int:
    return 0
