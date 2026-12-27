from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, EmailStr, Field, field_validator


class AuthRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)


class RegisterRequest(AuthRequest):
    name: str = Field(min_length=2, max_length=120)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: UUID
    name: str
    is_admin: bool


class EventCreate(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    description: str = ""
    category: str = "course"
    total_seats: int = Field(gt=0)
    starts_at: datetime | None = None


class EventOut(BaseModel):
    id: UUID
    title: str
    description: str
    category: str
    total_seats: int
    available_seats: int
    starts_at: datetime | None


class BookingRequest(BaseModel):
    event_id: UUID
    idempotency_key: str = Field(min_length=8, max_length=128)
    seat_numbers: list[int] = Field(min_length=1, max_length=40)

    @field_validator("seat_numbers")
    @classmethod
    def validate_seat_numbers(cls, seats: list[int]) -> list[int]:
        if any(seat < 1 or seat > 1000 for seat in seats):
            raise ValueError("Seat numbers must be between 1 and 1000")
        if len(set(seats)) != len(seats):
            raise ValueError("Duplicate seat numbers are not allowed")
        return seats


class BookingOut(BaseModel):
    id: UUID
    event_id: UUID
    status: str
    expires_at: datetime | None
    created_at: datetime
    seat_number: int
    event_title: str | None = None


class AdminPasswordRequest(BaseModel):
    password: str = Field(min_length=8)


class AgentRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


class AgentResponse(BaseModel):
    reply: str
    action: str | None = None
    target: str | None = None
    source: str = "local"


class SimulatorRequest(BaseModel):
    event_id: UUID
    concurrency: int = Field(ge=10, le=1000)
    mode: str = Field(pattern="^(safe|unsafe)$")
    replay: bool = False
