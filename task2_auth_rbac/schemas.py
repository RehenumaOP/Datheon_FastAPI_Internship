from pydantic import BaseModel, Field


# ---------- Book models (same as Task 1) ----------
class BookCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    author: str = Field(..., min_length=1, max_length=100)
    price: float = Field(..., gt=0)
    published_year: int = Field(..., ge=1000, le=2100)


class Book(BookCreate):
    id: int


# ---------- User models ----------
class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=30)
    password: str = Field(..., min_length=8, max_length=64)


class UserOut(BaseModel):
    # No password here, so it can never leak in a response
    username: str
    role: str


class Token(BaseModel):
    access_token: str
    token_type: str