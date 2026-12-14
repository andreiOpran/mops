"""When the collector worked (US-09) and which days were processed (T-08). See docs/model-date.md, section 2.2."""

from datetime import date, datetime

from sqlalchemy import Date, DateTime, Integer, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class CollectionPeriod(Base):
    """A stretch of time without interruptions in the collection. The time
    between two periods is a gap in the data."""

    __tablename__ = "collection_periods"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # first and last successful poll
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, unique=True)
    ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ProcessedDay(Base):
    """A day (UTC) of the collector's archive whose arrivals and delays are in
    the database."""

    __tablename__ = "processed_days"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
