from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

app = FastAPI(title="BookStore API", version="1.0.0")


# ---------- Models ----------
# Data the client sends when creating or updating a book
class BookCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    author: str = Field(..., min_length=1, max_length=100)
    price: float = Field(..., gt=0)
    published_year: int = Field(..., ge=1000, le=2100)


# Data the server sends back (adds the id)
class Book(BookCreate):
    id: int


# ---------- In-memory storage ----------
books: dict[int, Book] = {}
next_id = 1


# Find a book or return 404
def get_book_or_404(book_id: int) -> Book:
    if book_id not in books:
        raise HTTPException(status_code=404, detail="Book not found")
    return books[book_id]


# ---------- Endpoints ----------
@app.get("/", summary="Health check")
async def home():
    return {"message": "BookStore API is running"}


@app.post(
    "/books",
    response_model=Book,
    status_code=201,
    summary="Add a new book",
    description="Creates a book. Price must be above 0.",
)
async def create_book(data: BookCreate):
    global next_id
    book = Book(id=next_id, **data.model_dump())
    books[next_id] = book
    next_id += 1
    return book


@app.get(
    "/books",
    response_model=list[Book],
    summary="List books",
    description="Filter by author, price range or year. Supports skip and limit.",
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
    # Apply a filter only if the client sent it
    if author:
        result = [b for b in result if author.lower() in b.author.lower()]
    if min_price is not None:
        result = [b for b in result if b.price >= min_price]
    if max_price is not None:
        result = [b for b in result if b.price <= max_price]
    if published_year:
        result = [b for b in result if b.published_year == published_year]
    return result[skip : skip + limit]


@app.get("/books/{book_id}", response_model=Book, summary="Get one book")
async def get_book(book_id: int):
    return get_book_or_404(book_id)


@app.put("/books/{book_id}", response_model=Book, summary="Update a book")
async def update_book(book_id: int, data: BookCreate):
    get_book_or_404(book_id)  # 404 if missing
    updated = Book(id=book_id, **data.model_dump())
    books[book_id] = updated
    return updated


@app.delete("/books/{book_id}", status_code=204, summary="Delete a book")
async def delete_book(book_id: int):
    get_book_or_404(book_id)
    del books[book_id]