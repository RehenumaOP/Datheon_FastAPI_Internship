from typing import Annotated, Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.security import OAuth2PasswordRequestForm

from auth import (
    create_access_token,
    get_current_user,
    password_hash,
    require_admin,
    users,
)
from schemas import Book, BookCreate, Token, UserCreate, UserOut

app = FastAPI(title="BookStore API", version="2.0.0")

# ---------- In-memory books ----------
books: dict[int, Book] = {}
next_id = 1


def get_book_or_404(book_id: int) -> Book:
    if book_id not in books:
        raise HTTPException(status_code=404, detail="Book not found")
    return books[book_id]


# ================= Public routes =================
@app.get("/", summary="Health check")
async def home():
    return {"message": "BookStore API is running"}


@app.post("/register", response_model=UserOut, status_code=201, summary="Create an account")
async def register(data: UserCreate):
    if data.username in users:
        raise HTTPException(status_code=409, detail="Username already taken")
    users[data.username] = {
        "username": data.username,
        "hashed_password": password_hash.hash(data.password),  # never store the plain password
        "role": "user",  # everyone registers as a normal user
    }
    return users[data.username]


@app.post("/login", response_model=Token, summary="Log in and get a token")
async def login(form: Annotated[OAuth2PasswordRequestForm, Depends()]):
    user = users.get(form.username)
    if not user or not password_hash.verify(form.password, user["hashed_password"]):
        raise HTTPException(
            status_code=401,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return Token(access_token=create_access_token(user["username"]), token_type="bearer")


# ================= Logged-in users =================
@app.get("/users/me", response_model=UserOut, summary="Show the logged-in user")
async def read_me(user: Annotated[dict, Depends(get_current_user)]):
    return user


@app.get(
    "/books",
    response_model=list[Book],
    summary="List books",
    description="Needs login. Filter by author, price range or year.",
    dependencies=[Depends(get_current_user)],
)
async def list_books(
    author: Optional[str] = None,
    min_price: Optional[float] = Query(None, ge=0),
    max_price: Optional[float] = Query(None, ge=0),
    published_year: Optional[int] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=100),
):
    result = list(books.values())
    if author:
        result = [b for b in result if author.lower() in b.author.lower()]
    if min_price is not None:
        result = [b for b in result if b.price >= min_price]
    if max_price is not None:
        result = [b for b in result if b.price <= max_price]
    if published_year:
        result = [b for b in result if b.published_year == published_year]
    return result[skip : skip + limit]


@app.get(
    "/books/{book_id}",
    response_model=Book,
    summary="Get one book",
    description="Needs login.",
    dependencies=[Depends(get_current_user)],
)
async def get_book(book_id: int):
    return get_book_or_404(book_id)


# ================= Admin only =================
@app.post(
    "/books",
    response_model=Book,
    status_code=201,
    summary="Add a new book",
    description="Admin only.",
    dependencies=[Depends(require_admin)],
)
async def create_book(data: BookCreate):
    global next_id
    book = Book(id=next_id, **data.model_dump())
    books[next_id] = book
    next_id += 1
    return book


@app.put(
    "/books/{book_id}",
    response_model=Book,
    summary="Update a book",
    description="Admin only.",
    dependencies=[Depends(require_admin)],
)
async def update_book(book_id: int, data: BookCreate):
    get_book_or_404(book_id)
    updated = Book(id=book_id, **data.model_dump())
    books[book_id] = updated
    return updated


@app.delete(
    "/books/{book_id}",
    status_code=204,
    summary="Delete a book",
    description="Admin only.",
    dependencies=[Depends(require_admin)],
)
async def delete_book(book_id: int):
    get_book_or_404(book_id)
    del books[book_id]