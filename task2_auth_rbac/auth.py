import os
from datetime import datetime, timedelta, timezone
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from jwt.exceptions import InvalidTokenError
from pwdlib import PasswordHash

# ---------- Settings (read from environment variables) ----------
SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-secret-key-change-me-0123456789")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin12345")
ALGORITHM = "HS256"
TOKEN_MINUTES = 30

# ---------- Tools ----------
password_hash = PasswordHash.recommended()               # Argon2 hashing
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")   # where clients get a token

# ---------- In-memory users: {username: {...}} ----------
users: dict[str, dict] = {}

# One admin account so someone can manage books
users["admin"] = {
    "username": "admin",
    "hashed_password": password_hash.hash(ADMIN_PASSWORD),
    "role": "admin",
}


# ---------- Token ----------
def create_access_token(username: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=TOKEN_MINUTES)
    return jwt.encode({"sub": username, "exp": expire}, SECRET_KEY, algorithm=ALGORITHM)


# ---------- Dependencies (checks that run before a route) ----------
def get_current_user(token: Annotated[str, Depends(oauth2_scheme)]) -> dict:
    """Read the token and return the user, or raise 401."""
    error = HTTPException(
        status_code=401,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except InvalidTokenError:  # bad signature or expired
        raise error
    user = users.get(payload.get("sub"))
    if user is None:
        raise error
    return user


def require_admin(user: Annotated[dict, Depends(get_current_user)]) -> dict:
    """Only admins pass. Everyone else gets 403."""
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return user