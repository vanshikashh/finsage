"""
Auth: password hashing, JWT issuing/verification, and the
get_current_user dependency every user-scoped route depends on.

SECRET_KEY below is a placeholder for local development ONLY. Before this
ever runs anywhere but localhost, it must come from an environment
variable (e.g. os.environ["FINSAGE_SECRET_KEY"]) — a hardcoded secret in
source control means anyone with the repo can forge tokens for any user.
Flagging this explicitly rather than quietly hardcoding it, the same way
db.py is explicit that SQLite is a dev stand-in for the real Postgres
schema.
"""

import os
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.user import User

SECRET_KEY = os.environ.get("FINSAGE_SECRET_KEY", "dev-only-insecure-secret-change-me")
ALGORITHM = "HS256"
TOKEN_EXPIRES_HOURS = 24 * 7  # a week — reasonable for a personal-finance dashboard, not a bank vault

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    # bcrypt truncates at 72 bytes internally regardless; encoding here
    # explicitly rather than depending on that silent truncation.
    return bcrypt.hashpw(password.encode("utf-8")[:72], bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8")[:72], password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user_id: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=TOKEN_EXPIRES_HOURS)
    payload = {"sub": user_id, "exp": expire}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise unauthorized
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get("sub")
        if not user_id:
            raise unauthorized
    except jwt.PyJWTError:
        raise unauthorized

    user = db.get(User, user_id)
    if not user:
        raise unauthorized
    return user
