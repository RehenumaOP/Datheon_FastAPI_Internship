from datetime import datetime

from pydantic import AliasPath, BaseModel, ConfigDict, Field


# ---------- Books ----------
class BookCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    author: str = Field(..., min_length=1, max_length=100)
    price: float = Field(..., gt=0)
    published_year: int = Field(..., ge=1000, le=2100)


class Book(BookCreate):
    id: int
    model_config = ConfigDict(from_attributes=True)  # lets Pydantic read database objects


# ---------- Users ----------
class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=30)
    password: str = Field(..., min_length=8, max_length=64)


class UserOut(BaseModel):
    username: str
    role: str
    model_config = ConfigDict(from_attributes=True)


class UserSummary(UserOut):
    note_count: int  # comes from a database join


class Token(BaseModel):
    access_token: str
    token_type: str


# ---------- Notes ----------
class NoteCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=100)
    content: str = Field(..., min_length=1, max_length=2000)


class NoteOut(NoteCreate):
    id: int
    # Reads note.owner.username through the relationship
    owner_username: str = Field(validation_alias=AliasPath("owner", "username"))
    model_config = ConfigDict(from_attributes=True)


# ---------- Notifications (new in Task 4) ----------
class NotificationOut(BaseModel):
    id: int
    kind: str
    recipient: str
    message: str
    status: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)
