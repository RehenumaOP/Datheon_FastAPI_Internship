from contextlib import asynccontextmanager
from typing import Annotated, Optional

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

import models
import notifications
import schemas
from auth import (
    DB,
    CurrentUser,
    create_access_token,
    get_current_user,
    password_hash,
    require_admin,
    seed_admin,
)
from database import Base, SessionLocal, engine
from ratelimit import global_limiter, login_limiter, register_limiter


# ---------- Startup: create tables, make sure the admin exists ----------
@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as db:
        await seed_admin(db)
    yield
    await engine.dispose()


# dependencies=[...] on the app means the global limit protects EVERY route
app = FastAPI(
    title="BookStore Microservice",
    version="4.0.0",
    lifespan=lifespan,
    dependencies=[Depends(global_limiter)],
)


# ================= Public =================
@app.get("/", summary="Health check")
async def home():
    return {"message": "BookStore API is running"}


@app.post(
    "/register",
    response_model=schemas.UserOut,
    status_code=201,
    summary="Create an account",
    description="Sends a welcome email in the background. Limited to a few sign-ups per minute.",
    dependencies=[Depends(register_limiter)],
)
async def register(data: schemas.UserCreate, db: DB, background_tasks: BackgroundTasks):
    existing = await db.execute(select(models.User).where(models.User.username == data.username))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Username already taken")
    user = models.User(
        username=data.username,
        hashed_password=password_hash.hash(data.password),
        role="user",  # everyone registers as a normal user
    )
    db.add(user)
    await db.commit()
    # The response is sent first. The email job runs after it.
    background_tasks.add_task(notifications.notify_welcome, user.username)
    return user


@app.post(
    "/login",
    response_model=schemas.Token,
    summary="Log in and get a token",
    description="Limited to a few attempts per minute, to slow down password guessing.",
    dependencies=[Depends(login_limiter)],
)
async def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], db: DB):
    result = await db.execute(select(models.User).where(models.User.username == form.username))
    user = result.scalar_one_or_none()
    if not user or not password_hash.verify(form.password, user.hashed_password):
        raise HTTPException(
            status_code=401,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return schemas.Token(access_token=create_access_token(user.username), token_type="bearer")


# ================= Logged-in users =================
@app.get("/users/me", response_model=schemas.UserOut, summary="Show the logged-in user")
async def read_me(user: CurrentUser):
    return user


# ---------- Books: everyone logged in can read ----------
@app.get(
    "/books",
    response_model=list[schemas.Book],
    summary="List books",
    description="Needs login. Filter by author, price range or year.",
    dependencies=[Depends(get_current_user)],
)
async def list_books(
    db: DB,
    author: Optional[str] = None,
    min_price: Optional[float] = Query(None, ge=0),
    max_price: Optional[float] = Query(None, ge=0),
    published_year: Optional[int] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=100),
):
    query = select(models.Book).order_by(models.Book.id)
    if author:
        query = query.where(models.Book.author.ilike(f"%{author}%"))
    if min_price is not None:
        query = query.where(models.Book.price >= min_price)
    if max_price is not None:
        query = query.where(models.Book.price <= max_price)
    if published_year:
        query = query.where(models.Book.published_year == published_year)
    result = await db.execute(query.offset(skip).limit(limit))
    return result.scalars().all()


async def get_book_or_404(db: DB, book_id: int) -> models.Book:
    book = await db.get(models.Book, book_id)
    if book is None:
        raise HTTPException(status_code=404, detail="Book not found")
    return book


@app.get(
    "/books/{book_id}",
    response_model=schemas.Book,
    summary="Get one book",
    description="Needs login.",
    dependencies=[Depends(get_current_user)],
)
async def get_book(book_id: int, db: DB):
    return await get_book_or_404(db, book_id)


# ---------- Books: admin only ----------
@app.post(
    "/books",
    response_model=schemas.Book,
    status_code=201,
    summary="Add a new book",
    description="Admin only. Emails every user and calls the webhook, in the background.",
    dependencies=[Depends(require_admin)],
)
async def create_book(data: schemas.BookCreate, db: DB, background_tasks: BackgroundTasks):
    book = models.Book(**data.model_dump())
    db.add(book)
    await db.commit()
    # Plain dict, not the database object: the job runs after this session is closed
    background_tasks.add_task(notifications.notify_new_book, schemas.Book.model_validate(book).model_dump())
    return book


@app.put(
    "/books/{book_id}",
    response_model=schemas.Book,
    summary="Update a book",
    description="Admin only.",
    dependencies=[Depends(require_admin)],
)
async def update_book(book_id: int, data: schemas.BookCreate, db: DB):
    book = await get_book_or_404(db, book_id)
    for field, value in data.model_dump().items():
        setattr(book, field, value)
    await db.commit()
    return book


@app.delete(
    "/books/{book_id}",
    status_code=204,
    summary="Delete a book",
    description="Admin only.",
    dependencies=[Depends(require_admin)],
)
async def delete_book(book_id: int, db: DB):
    book = await get_book_or_404(db, book_id)
    await db.delete(book)
    await db.commit()


# ---------- Notes: every user owns their own notes ----------
async def get_my_note_or_404(db: DB, note_id: int, user: models.User) -> models.Note:
    """Find a note that belongs to this user. Someone else's note looks like 'not found'."""
    result = await db.execute(
        select(models.Note)
        .options(selectinload(models.Note.owner))  # load the owner now (async cannot load later)
        .where(models.Note.id == note_id, models.Note.owner_id == user.id)
    )
    note = result.scalar_one_or_none()
    if note is None:
        raise HTTPException(status_code=404, detail="Note not found")
    return note


@app.post("/notes", response_model=schemas.NoteOut, status_code=201, summary="Add a note")
async def create_note(data: schemas.NoteCreate, user: CurrentUser, db: DB):
    note = models.Note(**data.model_dump(), owner=user)
    db.add(note)
    await db.commit()
    return note


@app.get("/notes", response_model=list[schemas.NoteOut], summary="List my notes")
async def list_notes(user: CurrentUser, db: DB):
    result = await db.execute(
        select(models.Note)
        .options(selectinload(models.Note.owner))
        .where(models.Note.owner_id == user.id)
        .order_by(models.Note.id)
    )
    return result.scalars().all()


@app.get("/notes/{note_id}", response_model=schemas.NoteOut, summary="Get one of my notes")
async def get_note(note_id: int, user: CurrentUser, db: DB):
    return await get_my_note_or_404(db, note_id, user)


@app.put("/notes/{note_id}", response_model=schemas.NoteOut, summary="Update one of my notes")
async def update_note(note_id: int, data: schemas.NoteCreate, user: CurrentUser, db: DB):
    note = await get_my_note_or_404(db, note_id, user)
    note.title = data.title
    note.content = data.content
    await db.commit()
    return note


@app.delete("/notes/{note_id}", status_code=204, summary="Delete one of my notes")
async def delete_note(note_id: int, user: CurrentUser, db: DB):
    note = await get_my_note_or_404(db, note_id, user)
    await db.delete(note)
    await db.commit()


# ---------- Admin ----------
@app.get(
    "/admin/users",
    response_model=list[schemas.UserSummary],
    summary="List users with their note counts",
    description="Admin only. Joins users with notes and counts them.",
    dependencies=[Depends(require_admin)],
)
async def list_users(db: DB):
    result = await db.execute(
        select(models.User.username, models.User.role, func.count(models.Note.id).label("note_count"))
        .outerjoin(models.Note, models.Note.owner_id == models.User.id)
        .group_by(models.User.id)
        .order_by(models.User.id)
    )
    return [
        schemas.UserSummary(username=row.username, role=row.role, note_count=row.note_count)
        for row in result
    ]


@app.get(
    "/admin/notifications",
    response_model=list[schemas.NotificationOut],
    summary="Recent notifications",
    description="Admin only. Shows what the background jobs did, newest first.",
    dependencies=[Depends(require_admin)],
)
async def list_notifications(db: DB, limit: int = Query(50, ge=1, le=200)):
    result = await db.execute(
        select(models.Notification).order_by(models.Notification.id.desc()).limit(limit)
    )
    return result.scalars().all()
