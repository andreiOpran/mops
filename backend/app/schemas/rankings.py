"""Response schemas for the rankings of lines and stations."""

from datetime import date

from pydantic import BaseModel

from app.transit import VehicleType

TOO_FEW_MESSAGE = "Prea puține observații în intervalul selectat."


class RankedDelay(BaseModel):
    observation_count: int
    mean_delay_seconds: float
    # Share of arrivals on time, 0-100.
    on_time_pct: float


class RankedLine(RankedDelay):
    """A line, both directions together."""

    route_id: str
    short_name: str
    vehicle_type: VehicleType
    color: str | None
    # Route ends, as in the search results.
    termini: list[str]


class RankedStation(RankedDelay):
    """A station, all its platforms together."""

    station_id: str
    name: str
    description: str | None


class Rankings(BaseModel):
    date_from: date
    date_to: date
    # Lines and stations with fewer arrivals are left out.
    min_observations: int
    # Highest mean delay first, at most `limit` of each.
    lines: list[RankedLine]
    stations: list[RankedStation]
    # How many are ranked in total: the largest useful `limit`.
    line_count: int
    station_count: int
    # Set when both lists are empty: no arrivals at all, or too few.
    message: str | None
