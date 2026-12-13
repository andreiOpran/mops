"""Accounts: sign up, log in, refresh, log out, delete (see app/auth.py).

The refresh token lives in an httpOnly cookie limited to /api/auth, so page
scripts cannot read it and other requests do not carry it.
"""

import re

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import (
    MAX_PASSWORD_BYTES,
    Login,
    Tokens,
    check_password,
    current_login,
    end_session_by_refresh_token,
    hash_password,
    now,
    open_session,
    refresh_session,
)
from app.config import settings
from app.db import get_session
from app.models import User
from app.schemas.auth import Account, Credentials, LoggedIn, PasswordConfirmation

router = APIRouter(prefix="/api/auth", tags=["auth"])

REFRESH_COOKIE = "refresh_token"
MIN_PASSWORD_LENGTH = 8
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _account(user: User) -> Account:
    return Account(id=user.id, email=user.email, created_at=user.created_at)


def _logged_in(response: Response, user: User, tokens: Tokens) -> LoggedIn:
    response.set_cookie(
        REFRESH_COOKIE,
        tokens.refresh_token,
        max_age=max(0, int((tokens.session_expires_at - now()).total_seconds())),
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/api/auth",
    )
    return LoggedIn(
        access_token=tokens.access_token,
        expires_in=settings.access_token_minutes * 60,
        user=_account(user),
    )


def _forget_cookie(response: Response) -> None:
    response.delete_cookie(REFRESH_COOKIE, path="/api/auth", secure=settings.cookie_secure, httponly=True, samesite="strict")


def _check_new_credentials(credentials: Credentials) -> str:
    """The normalised email, or 422 when the email or the password is not acceptable."""
    email = credentials.email.strip().lower()
    if not EMAIL.match(email):
        raise HTTPException(422, "Adresa de e-mail nu este validă.")
    if len(credentials.password) < MIN_PASSWORD_LENGTH:
        raise HTTPException(422, f"Parola trebuie să aibă cel puțin {MIN_PASSWORD_LENGTH} caractere.")
    if len(credentials.password.encode()) > MAX_PASSWORD_BYTES:
        raise HTTPException(422, f"Parola poate avea cel mult {MAX_PASSWORD_BYTES} de octeți.")
    return email


@router.post("/register", status_code=201)
def register(credentials: Credentials, response: Response, db: Session = Depends(get_session)) -> LoggedIn:
    """Create an account (unique email, password of at least 8 characters) and log in."""
    email = _check_new_credentials(credentials)
    user = User(email=email, password_hash=hash_password(credentials.password))
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Există deja un cont cu această adresă de e-mail.") from None
    tokens = open_session(db, user)
    db.commit()
    return _logged_in(response, user, tokens)


@router.post("/login")
def login(credentials: Credentials, response: Response, db: Session = Depends(get_session)) -> LoggedIn:
    user = db.scalar(select(User).where(User.email == credentials.email.strip().lower()))
    # The same answer for an unknown email and a wrong password.
    if user is None or not check_password(credentials.password, user.password_hash):
        raise HTTPException(401, "E-mail sau parolă greșită.")
    tokens = open_session(db, user)
    db.commit()
    return _logged_in(response, user, tokens)


@router.post("/refresh", response_model=LoggedIn)
def refresh(
    response: Response,
    refresh_token: str | None = Cookie(default=None),
    db: Session = Depends(get_session),
) -> LoggedIn | JSONResponse:
    """A new access token for the session in the refresh cookie (the cookie is
    replaced too). 401 once the session has ended: log in again."""
    tokens = refresh_session(db, refresh_token)
    if tokens is None:
        expired = JSONResponse({"detail": "Sesiunea a expirat. Autentificați-vă din nou."}, status_code=401)
        _forget_cookie(expired)
        return expired
    user = db.get(User, tokens.user_id)
    db.commit()
    return _logged_in(response, user, tokens)


@router.post("/logout", status_code=204)
def logout(
    response: Response,
    refresh_token: str | None = Cookie(default=None),
    db: Session = Depends(get_session),
) -> None:
    """End this browser's session: its access and refresh tokens stop working."""
    end_session_by_refresh_token(db, refresh_token)
    db.commit()
    _forget_cookie(response)


@router.get("/me")
def me(login: Login = Depends(current_login)) -> Account:
    return _account(login.user)


@router.delete("/me", status_code=204)
def delete_account(
    confirmation: PasswordConfirmation,
    response: Response,
    login: Login = Depends(current_login),
    db: Session = Depends(get_session),
) -> None:
    """Delete the account and everything belonging to it (sessions; favorites
    later), after confirming the password."""
    if not check_password(confirmation.password, login.user.password_hash):
        raise HTTPException(403, "Parola nu este corectă.")
    db.delete(login.user)
    db.commit()
    _forget_cookie(response)
