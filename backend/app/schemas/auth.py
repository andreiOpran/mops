"""Request and response schemas for accounts."""

from datetime import datetime

from pydantic import BaseModel


class Credentials(BaseModel):
    email: str
    password: str


class PasswordConfirmation(BaseModel):
    password: str


class Account(BaseModel):
    id: int
    email: str
    created_at: datetime


class LoggedIn(BaseModel):
    """Answer to register, login and refresh. The refresh token is not in the
    body: it travels only in its httpOnly cookie."""

    access_token: str
    token_type: str = "bearer"
    # Seconds until the access token expires.
    expires_in: int
    user: Account
