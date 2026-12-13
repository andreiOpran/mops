"""Response schemas for stop statistics (US-06)."""

from datetime import date, time

from pydantic import BaseModel

from app.transit import VehicleType


class DelayStats(BaseModel):
    """Delay statistics over a set of arrivals, in seconds.

    The delay fields are None when there is no observation.
    """

    observation_count: int
    mean_delay_seconds: float | None
    median_delay_seconds: float | None
    p90_delay_seconds: float | None
    # Share of arrivals on time, 0-100.
    on_time_pct: float | None


class StopLineStats(DelayStats):
    """One line serving the stop."""

    route_id: str
    short_name: str
    vehicle_type: VehicleType
    color: str | None
    # The most common headsign of the line at this stop.
    headsign: str | None


class MapStop(BaseModel):
    """A stop as a point on the map."""

    stop_id: str
    name: str
    description: str | None
    lat: float
    lon: float


class StopStats(BaseModel):
    stop_id: str
    name: str
    description: str | None
    date_from: date
    date_to: date
    # Scheduled local time window, start included, end excluded; None = all day.
    time_from: time | None
    time_to: time | None
    # All lines together.
    total: DelayStats
    # Lines with observations first, then the other lines the timetable sends here.
    lines: list[StopLineStats]
    # Set when there is no arrival in the range.
    message: str | None
