"""Live vehicle map response schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.transit import VehicleType


class LiveVehicle(BaseModel):
    vehicle_id: str
    trip_id: str
    route_id: str
    short_name: str
    vehicle_type: VehicleType
    color: str | None
    headsign: str | None
    latitude: float
    longitude: float
    updated_at: datetime
    next_stop_id: str | None
    next_stop: str | None
    delay_seconds: int | None
    status: Literal["on_time", "minor_delay", "major_delay", "unknown"]


class LiveVehicles(BaseModel):
    updated_at: datetime | None
    message: str | None
    vehicles: list[LiveVehicle]
