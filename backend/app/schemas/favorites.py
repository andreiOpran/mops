"""Response schemas for the favorites of an account."""

from datetime import date

from pydantic import BaseModel

from app.schemas.stops import DelayStats
from app.transit import VehicleType


class Favorites(BaseModel):
    """Identifiers only, in the order they were added."""

    lines: list[str]
    stations: list[str]


class FavoriteLine(DelayStats):
    """A line, both directions together."""

    route_id: str
    short_name: str
    vehicle_type: VehicleType
    color: str | None


class FavoriteStation(DelayStats):
    """A station, all its lines and platforms together."""

    station_id: str
    name: str
    description: str | None


class FavoritesDashboard(BaseModel):
    date_from: date
    date_to: date
    # In the order they were added.
    lines: list[FavoriteLine]
    stations: list[FavoriteStation]
