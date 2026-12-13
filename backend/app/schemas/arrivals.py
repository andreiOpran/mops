"""Response schemas for the recorded arrivals."""

from datetime import date, datetime

from pydantic import BaseModel


class ArrivalRecord(BaseModel):
    """One recorded arrival: the same fields as the CSV export. Times are ISO
    8601, Bucharest time."""

    service_date: date
    trip_id: str
    route_id: str
    # From the newest schedule version that has the line / stop.
    route_short_name: str | None
    stop_id: str
    stop_name: str | None
    stop_sequence: int
    # None: not calculated yet, or the first stop of the trip.
    scheduled_at: datetime | None
    observed_at: datetime
    delay_seconds: int | None
    method: str
    vehicle_id: str | None


class ArrivalPage(BaseModel):
    date_from: date
    date_to: date
    items: list[ArrivalRecord]
    # Send it back as `cursor` for the next page; None on the last page.
    next_cursor: str | None
