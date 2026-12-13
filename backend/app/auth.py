"""Passwords, login sessions and tokens.

- Passwords: bcrypt. bcrypt only reads the first 72 bytes, so longer
  passwords are refused instead of silently cut.
- A login opens a session that ends SESSION_DAYS later; then the user logs in
  again. The session holds the hash of a random refresh token, kept by the
  browser in an httpOnly cookie and replaced at every refresh.
- Requests carry a short-lived access token (JWT, ACCESS_TOKEN_MINUTES) naming
  the session. The session is checked on every request, so logging out or
  deleting the account takes effect at once, not when the token expires.
"""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_session
from app.models import User, UserSession

ALGORITHM = "HS256"
MAX_PASSWORD_BYTES = 72


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def check_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode(), password_hash.encode())


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Tokens:
    user_id: int
    access_token: str
    refresh_token: str
    # When the session ends, i.e. until when the refresh cookie is useful.
    session_expires_at: datetime


def access_token(user_id: int, session_id: str) -> str:
    issued = now()
    payload = {
        "sub": str(user_id),
        "sid": session_id,
        "iat": issued,
        "exp": issued + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)


def open_session(db: Session, user: User) -> Tokens:
    """A new login session for `user`, with its first pair of tokens."""
    refresh = secrets.token_urlsafe(32)
    row = UserSession(
        id=secrets.token_urlsafe(16),
        user_id=user.id,
        refresh_token_hash=_token_hash(refresh),
        expires_at=now() + timedelta(days=settings.session_days),
    )
    db.add(row)
    db.flush()
    return Tokens(user.id, access_token(user.id, row.id), refresh, row.expires_at)


def refresh_session(db: Session, refresh_token: str | None) -> Tokens | None:
    """New tokens for a valid refresh token; the old refresh token stops working.
    None when the token is unknown or its session has ended."""
    if not refresh_token:
        return None
    row = db.scalar(select(UserSession).where(UserSession.refresh_token_hash == _token_hash(refresh_token)))
    if row is None or row.expires_at <= now():
        return None
    refresh = secrets.token_urlsafe(32)
    row.refresh_token_hash = _token_hash(refresh)
    db.flush()
    return Tokens(row.user_id, access_token(row.user_id, row.id), refresh, row.expires_at)


def end_session_by_refresh_token(db: Session, refresh_token: str | None) -> None:
    if refresh_token:
        row = db.scalar(select(UserSession).where(UserSession.refresh_token_hash == _token_hash(refresh_token)))
        if row is not None:
            db.delete(row)
            db.flush()


@dataclass(frozen=True)
class Login:
    user: User
    session_id: str


def _unauthorized() -> HTTPException:
    return HTTPException(401, "Autentificare necesară.", headers={"WWW-Authenticate": "Bearer"})


def current_login(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_session),
) -> Login:
    """The user behind `Authorization: Bearer <access token>`, if the token is
    valid and its session still open; 401 otherwise."""
    if not authorization or not authorization.startswith("Bearer "):
        raise _unauthorized()
    try:
        payload = jwt.decode(authorization.removeprefix("Bearer "), settings.jwt_secret, algorithms=[ALGORITHM])
    except jwt.InvalidTokenError:
        raise _unauthorized() from None
    row = db.get(UserSession, payload.get("sid"))
    if row is None or row.expires_at <= now() or str(row.user_id) != payload.get("sub"):
        raise _unauthorized()
    user = db.get(User, row.user_id)
    if user is None:
        raise _unauthorized()
    return Login(user=user, session_id=row.id)
