"""Response schemas for line statistics."""

from datetime import date

from pydantic import BaseModel

from app.transit import VehicleType

NO_DATA_MESSAGE = "Nu există date pentru intervalul selectat."


class DirectionStats(BaseModel):
    """Delay statistics for one direction of a line, in seconds."""

    # None groups arrivals whose trip is not in their schedule version.
    direction_id: int | None
    # The most common trip headsign of the direction.
    headsign: str | None
    observation_count: int
    mean_delay_seconds: float
    median_delay_seconds: float
    p90_delay_seconds: float
    # Share of arrivals on time, 0-100.
    on_time_pct: float


class LineStats(BaseModel):
    route_id: str
    short_name: str
    vehicle_type: VehicleType
    color: str | None
    date_from: date
    date_to: date
    directions: list[DirectionStats]
    # Set when there is no arrival in the range.
    message: str | None


class HourDelay(BaseModel):
    """Arrivals scheduled in one hour of the day (Bucharest time)."""

    hour: int  # 0-23
    observation_count: int
    # None when the hour has no observation.
    mean_delay_seconds: float | None


class WeekdayDelay(BaseModel):
    """Arrivals of the service days falling on one day of the week."""

    weekday: int  # ISO: 1 = Monday ... 7 = Sunday
    observation_count: int
    # None when the day has no observation.
    mean_delay_seconds: float | None


class LinePatterns(BaseModel):
    """Mean delay of a line (both directions) by hour of day and day of week."""

    route_id: str
    short_name: str
    vehicle_type: VehicleType
    color: str | None
    date_from: date
    date_to: date
    # Always 24 entries, hour 0 first.
    hours: list[HourDelay]
    # Always 7 entries, Monday first.
    weekdays: list[WeekdayDelay]
    # The hour with the highest mean delay (the earliest on a tie); None without data.
    peak_hour: int | None
    # Set when there is no arrival in the range.
    message: str | None


class DelayBin(BaseModel):
    """Arrivals whose delay is in [from_seconds, to_seconds)."""

    # None: open-ended edge bin ("< -10 min", ">= +30 min").
    from_seconds: int | None
    to_seconds: int | None
    count: int
    # Share of all arrivals, 0-100.
    pct: float


class LineDistribution(BaseModel):
    """Delay distribution of a line (both directions) in 1-minute bins."""

    route_id: str
    short_name: str
    vehicle_type: VehicleType
    color: str | None
    date_from: date
    date_to: date
    observation_count: int
    # From the exact delays (on time: -1 min to +3 min, both included); None without data.
    early_pct: float | None
    on_time_pct: float | None
    late_pct: float | None
    # Every bin from "< -10 min" to ">= +30 min", empty ones included.
    bins: list[DelayBin]
    # Set when there is no arrival in the range.
    message: str | None


class PathStop(BaseModel):
    stop_id: str
    name: str
    lat: float
    lon: float


class DirectionPath(BaseModel):
    """The stops of one direction, in order (its longest trip)."""

    direction_id: int | None
    headsign: str | None
    stops: list[PathStop]


class LinePath(BaseModel):
    """Where a line runs, for drawing it on a map."""

    route_id: str
    short_name: str
    color: str | None
    directions: list[DirectionPath]
