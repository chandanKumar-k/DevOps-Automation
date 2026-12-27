from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth import current_user
from app.booking import cancel_booking, safe_book_many
from app.db import get_session
from app.events import event_bus
from app.models import Booking, BookingStatus, Event, User
from app.schemas import BookingOut, BookingRequest


router = APIRouter(prefix="/api/bookings", tags=["bookings"])


@router.post("", response_model=list[BookingOut])
async def reserve(
    payload: BookingRequest,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(current_user),
):
    try:
        bookings = await safe_book_many(
            session,
            payload.event_id,
            user.id,
            payload.idempotency_key,
            payload.seat_numbers,
        )
    except LookupError as exc:
        if str(exc) == "WAITLISTED":
            raise HTTPException(status.HTTP_409_CONFLICT, "No seats available; added to waiting list")
        if str(exc) == "SEAT_TAKEN":
            raise HTTPException(status.HTTP_409_CONFLICT, "This seat is already reserved")
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    for booking in bookings:
        await event_bus.publish(
            "lastseat.events",
            {"type": "booking", "event_id": str(payload.event_id), "status": booking.status.value},
        )
    return bookings


@router.get("/history", response_model=list[BookingOut])
async def history(
    session: AsyncSession = Depends(get_session),
    user: User = Depends(current_user),
):
    bookings = (await session.scalars(
        select(Booking)
        .where(
            Booking.user_id == user.id,
            Booking.status != BookingStatus.CANCELLED,
        )
        .order_by(Booking.created_at.desc())
    )).all()
    result: list[BookingOut] = []
    for booking in bookings:
        event = await session.get(Event, booking.event_id)
        result.append(
            BookingOut(
                id=booking.id,
                event_id=booking.event_id,
                status=booking.status.value,
                expires_at=booking.expires_at,
                created_at=booking.created_at,
                seat_number=booking.seat_number,
                event_title=event.title if event else "Deleted event",
            )
        )
    return result


@router.post("/{booking_id}/cancel", response_model=BookingOut)
async def cancel(
    booking_id: UUID,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(current_user),
):
    try:
        booking = await cancel_booking(session, booking_id, user.id)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    await event_bus.publish("lastseat.events", {"type": "cancel", "event_id": str(booking.event_id)})
    return booking
