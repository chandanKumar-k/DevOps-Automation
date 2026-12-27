from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth import admin_user, verify_password
from app.db import get_session
from app.models import Booking, BookingStatus, Event, User
from app.schemas import AdminPasswordRequest, EventCreate, EventOut


router = APIRouter(prefix="/api/events", tags=["events"])


@router.get("", response_model=list[EventOut])
async def list_events(session: AsyncSession = Depends(get_session)):
    return (await session.scalars(select(Event).order_by(Event.created_at.desc()))).all()


@router.post("", response_model=EventOut, status_code=status.HTTP_201_CREATED)
async def create_event(
    payload: EventCreate,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(admin_user),
):
    event = Event(**payload.model_dump(), available_seats=payload.total_seats)
    session.add(event)
    await session.commit()
    await session.refresh(event)
    return event


@router.get("/{event_id}", response_model=EventOut)
async def event_detail(event_id: UUID, session: AsyncSession = Depends(get_session)):
    event = await session.get(Event, event_id)
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Event not found")
    return event


@router.get("/{event_id}/seats")
async def occupied_seats(event_id: UUID, session: AsyncSession = Depends(get_session)):
    event = await session.get(Event, event_id)
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Event not found")
    seats = await session.scalars(
        select(Booking.seat_number).where(
            Booking.event_id == event_id,
            Booking.status.in_([BookingStatus.RESERVED, BookingStatus.CONFIRMED]),
        )
    )
    return {"occupied_seats": sorted(seats.all())}


@router.delete("/{event_id}")
async def delete_event(
    event_id: UUID,
    payload: AdminPasswordRequest,
    session: AsyncSession = Depends(get_session),
    admin: User = Depends(admin_user),
):
    if not verify_password(payload.password, admin.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid admin password")
    event = await session.get(Event, event_id)
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Event not found")
    await session.delete(event)
    await session.commit()
    return {"deleted": True, "event_id": str(event_id)}
