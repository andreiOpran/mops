"""Response schemas for stations (platforms of one place grouped together)."""

from datetime import date, time

from pydantic import BaseModel

from app.schemas.stops import DelayStats
from app.transit import VehicleType


class StationPoint(BaseModel):
    """A station as a point on the map or a search result."""

    station_id: str
    name: str
    # The locality, or the street when the station has one platform.
    description: str | None
    lat: float
    lon: float
    platform_count: int


class PlatformInfo(BaseModel):
    stop_id: str
    name: str
    description: str | None


class StationLineStats(DelayStats):
    """One line, in one direction, calling at the station."""

    route_id: str
    short_name: str
    vehicle_type: VehicleType
    color: str | None
    direction_id: int | None
    headsign: str | None


class StationStats(BaseModel):
    station_id: str
    name: str
    description: str | None
    lat: float
    lon: float
    date_from: date
    date_to: date
    time_from: time | None
    time_to: time | None
    # Every line and direction calling at any of the platforms: observed ones
    # first, then the others the timetable sends here.
    lines: list[StationLineStats]
    platforms: list[PlatformInfo]
    # Set when there is no arrival in the range.
    message: str | None
