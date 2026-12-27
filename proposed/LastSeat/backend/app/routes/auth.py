from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth import create_token, hash_password, verify_password
from app.db import get_session
from app.models import User
from app.schemas import AuthRequest, RegisterRequest, TokenResponse


router = APIRouter(prefix="/api/auth", tags=["authentication"])


@router.post("/register", response_model=TokenResponse)
async def register(payload: RegisterRequest, session: AsyncSession = Depends(get_session)):
    if await session.scalar(select(User).where(User.email == str(payload.email))):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    user = User(email=str(payload.email), name=payload.name, password_hash=hash_password(payload.password))
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return TokenResponse(access_token=create_token(user.id, user.is_admin), user_id=user.id, name=user.name, is_admin=user.is_admin)


@router.post("/login", response_model=TokenResponse)
async def login(payload: AuthRequest, session: AsyncSession = Depends(get_session)):
    user = await session.scalar(select(User).where(User.email == str(payload.email)))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    return TokenResponse(access_token=create_token(user.id, user.is_admin), user_id=user.id, name=user.name, is_admin=user.is_admin)
