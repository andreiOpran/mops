"""User accounts, their login sessions and favorites.

A user is only an email and a password hash, nothing else personal. Each login is a session
that ends 7 days later; deleting the account deletes its sessions and favorites with it.
"""

from datetime import datetime

from sqlalchemy import CHAR, DateTime, Enum, ForeignKey, Integer, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Stored lowercased, so "Ana@x.ro" and "ana@x.ro" are the same account.
    email: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class UserSession(Base):
    __tablename__ = "sessions"

    # Random, also carried by the access tokens of this session.
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    # SHA-256 of the current refresh token; the token itself is never stored.
    refresh_token_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    # Fixed at login: after it the user logs in again, however often the token was refreshed.
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Favorite(Base):
    __tablename__ = "favorites"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    kind: Mapped[str] = mapped_column(Enum("line", "station", name="favorite_kind"), primary_key=True)
    # route_id, or the stop_id of a platform of the station: GTFS codes, so a
    # favorite outlives the schedule version it was added from.
    ref_id: Mapped[str] = mapped_column(Text, primary_key=True)
    # The order shown; the real time, not the start of the transaction.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.clock_timestamp()
    )
