import asyncio
import sys
from getpass import getpass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select
from app.auth import hash_password
from app.config import get_settings
from app.db import SessionLocal, engine
from app.models import Base, User


async def main() -> None:
    if get_settings().database_url.startswith("sqlite"):
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
    async with SessionLocal() as session:
        email = "admin@lastseat.example"
        if await session.scalar(select(User).where(User.email == email)):
            print("The demo account already exists. No changes made.")
            return
        password = getpass("Choose a local demo password (12–72 bytes): ")
        if not 12 <= len(password.encode()) <= 72:
            raise SystemExit("Use a password between 12 and 72 bytes.")
        session.add(User(email=email, name="LastSeat Administrator",
                         password_hash=hash_password(password), is_admin=True))
        await session.commit()
        print(f"Created {email}")


if __name__ == "__main__":
    asyncio.run(main())
