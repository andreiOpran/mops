"""Saving the departures from the first stop of each trip, with their delay (US-17)."""

from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on, insert
from sqlalchemy.orm import Session

from app.delays.calculator import version_picker
from app.delays.schedule import scheduled_at
from app.departures.detector import Departure
from app.models import Departure as DepartureRow
from app.models import Stop, StopTime, Trip

# PostgreSQL accepts at most 65,535 parameters per statement: 10 columns x 5,000 rows fits.
_BATCH = 5_000


def save_departures(session: Session, departures: list[Departure]) -> int:
    """Insert the departures from the first stop of the trip in the timetable in
    force at that moment; the others are left out. Those already stored for the
    same (service_date, trip_id) are kept as they are. Returns how many were new."""
    pick_version = version_picker(session)
    by_version: dict[int, list[Departure]] = defaultdict(list)
    for departure in departures:
        version = pick_version(departure.observed_at)
        if version is not None:
            by_version[version].append(departure)

    new = 0
    for version, found in by_version.items():
        for start in range(0, len(found), _BATCH):
            batch = found[start : start + _BATCH]
            first_stops = _first_stops(session, version, {departure.trip_id for departure in batch})
            new += _insert(
                session,
                [
                    _row(departure, version, *first_stops[departure.trip_id, departure.stop_sequence])
                    for departure in batch
                    if (departure.trip_id, departure.stop_sequence) in first_stops
                ],
            )
    return new


def _first_stops(session: Session, version: int, trip_ids: set[str]) -> dict[tuple[str, int], tuple[str, int]]:
    """(stop_id, scheduled seconds) of the first stop (lowest stop_sequence) of
    each trip, by (trip_id, stop_sequence); trips without a time are left out."""
    rows = session.execute(
        select(
            Trip.trip_id,
            StopTime.stop_sequence,
            Stop.stop_id,
            func.coalesce(StopTime.departure_seconds, StopTime.arrival_seconds),
        )
        .join(StopTime, StopTime.trip_pk == Trip.id)
        .join(Stop, Stop.id == StopTime.stop_pk)
        .where(Trip.feed_version_id == version, Trip.trip_id.in_(trip_ids))
        .ext(distinct_on(Trip.trip_id))
        .order_by(Trip.trip_id, StopTime.stop_sequence)
    )
    return {(trip_id, sequence): (stop_id, seconds) for trip_id, sequence, stop_id, seconds in rows if seconds is not None}


def _row(departure: Departure, version: int, stop_id: str, seconds: int) -> dict:
    planned = scheduled_at(departure.service_date, seconds)
    return {
        "service_date": departure.service_date,
        "feed_version_id": version,
        "trip_id": departure.trip_id,
        "route_id": departure.route_id,
        "stop_id": stop_id,
        "stop_sequence": departure.stop_sequence,
        "scheduled_at": planned,
        "observed_at": departure.observed_at,
        "delay_seconds": round((departure.observed_at - planned).total_seconds()),
        "vehicle_id": departure.vehicle_id,
    }


def _insert(session: Session, rows: list[dict]) -> int:
    if not rows:
        return 0
    statement = (
        insert(DepartureRow)
        .values(rows)
        .on_conflict_do_nothing(index_elements=["service_date", "trip_id"])
        .returning(DepartureRow.id)
    )
    return len(session.execute(statement).all())
