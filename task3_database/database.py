import os

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

# The database is one file next to the app. Change the URL to use another database.
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./bookstore.db")

engine = create_async_engine(DATABASE_URL)

# Makes a new session (a "conversation" with the database) when we call it.
# expire_on_commit=False keeps objects usable after commit in async code.
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    """All table classes inherit from this."""


async def get_db():
    """One session per request. FastAPI closes it when the request ends."""
    async with SessionLocal() as session:
        yield session