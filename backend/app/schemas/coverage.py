"""Response schemas for the data coverage (US-09)."""

from datetime import date, datetime

from pydantic import BaseModel


class DayCoverage(BaseModel):
    day: date
    # Share of the day in which the collection worked, 0-100. None = unknown:
    # before the collection started or after the last known poll.
    uptime_pct: float | None


class CollectionGap(BaseModel):
    """More than 5 minutes without data. Times in Bucharest."""

    started_at: datetime
    ended_at: datetime
    duration_seconds: int


class Coverage(BaseModel):
    date_from: date
    date_to: date
    # First and last known poll of the whole collection.
    collected_from: datetime | None
    collected_until: datetime | None
    days: list[DayCoverage]
    gaps: list[CollectionGap]
    # Set when nothing is known about any of the days.
    message: str | None
