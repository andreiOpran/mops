"""Current surface-vehicle positions enriched with timetable and live estimates."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from urllib.error import URLError
from urllib.request import Request, urlopen

from fastapi import HTTPException
from google.protobuf.message import DecodeError
from google.transit import gtfs_realtime_pb2
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.delays.schedule import scheduled_at
from app.models import FeedVersion, Route, Stop, StopTime, Trip
from app.transit import vehicle_type

VEHICLE_POSITIONS_URL = "https://gtfs.tpbi.ro/api/gtfs-rt/vehiclePositions"
TRIP_UPDATES_URL = "https://gtfs.tpbi.ro/api/gtfs-rt/tripUpdates"
FETCH_TIMEOUT_SECONDS = 4
FEED_CACHE_SECONDS = 15
MAX_FEED_AGE = timedelta(minutes=2)
MAX_POSITION_AGE = timedelta(minutes=2)
MAX_FUTURE_SKEW = timedelta(seconds=30)
MINOR_DELAY_MAX_SECONDS = 600


@dataclass(frozen=True)
class VehiclePosition:
    vehicle_id: str
    trip_id: str
    service_date: date
    route_id: str
    latitude: float
    longitude: float
    stop_id: str
    stop_sequence: int | None
    current_status: int
    timestamp: datetime


@dataclass(frozen=True)
class StopEstimate:
    stop_id: str
    arrival_at: datetime


@dataclass(frozen=True)
class VehicleSnapshot:
    header_time: datetime
    positions: tuple[VehiclePosition, ...]
    estimates: dict[tuple[date, str, int], StopEstimate]
    estimates_error: str | None = None
    estimates_header_time: datetime | None = None


_cache_lock = threading.Lock()
_cache_at = 0.0
_cache: VehicleSnapshot | None = None
_cache_error: str | None = None


def _feed(url: str) -> gtfs_realtime_pb2.FeedMessage:
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(request, timeout=FETCH_TIMEOUT_SECONDS) as response:
        data = response.read()
    message = gtfs_realtime_pb2.FeedMessage()
    message.ParseFromString(data)
    if not message.header.timestamp:
        raise ValueError("Feed-ul GTFS-Realtime nu are timestamp.")
    return message


def _download_snapshot() -> VehicleSnapshot:
    positions_feed = _feed(VEHICLE_POSITIONS_URL)
    header_time = datetime.fromtimestamp(positions_feed.header.timestamp, UTC)
    positions: list[VehiclePosition] = []
    for entity in positions_feed.entity:
        if not entity.HasField("vehicle"):
            continue
        vehicle = entity.vehicle
        if not (vehicle.trip.trip_id and vehicle.trip.start_date and vehicle.HasField("position")):
            continue
        try:
            service_date = datetime.strptime(vehicle.trip.start_date, "%Y%m%d").date()
        except ValueError:
            continue
        latitude, longitude = vehicle.position.latitude, vehicle.position.longitude
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            continue
        position_time = datetime.fromtimestamp(vehicle.timestamp, UTC) if vehicle.timestamp else header_time
        positions.append(
            VehiclePosition(
                vehicle_id=vehicle.vehicle.id or entity.id,
                trip_id=vehicle.trip.trip_id,
                service_date=service_date,
                route_id=vehicle.trip.route_id,
                latitude=latitude,
                longitude=longitude,
                stop_id=vehicle.stop_id,
                stop_sequence=vehicle.current_stop_sequence if vehicle.HasField("current_stop_sequence") else None,
                current_status=vehicle.current_status,
                timestamp=position_time,
            )
        )

    estimates: dict[tuple[date, str, int], StopEstimate] = {}
    estimates_error = None
    estimates_header_time = None
    try:
        updates_feed = _feed(TRIP_UPDATES_URL)
        estimates_header_time = datetime.fromtimestamp(updates_feed.header.timestamp, UTC)
        for entity in updates_feed.entity:
            if not entity.HasField("trip_update"):
                continue
            trip = entity.trip_update.trip
            if not (trip.trip_id and trip.start_date):
                continue
            try:
                service_date = datetime.strptime(trip.start_date, "%Y%m%d").date()
            except ValueError:
                continue
            for stop in entity.trip_update.stop_time_update:
                if (
                    not stop.HasField("stop_sequence")
                    or not stop.HasField("arrival")
                    or not stop.arrival.time
                    or stop.schedule_relationship == gtfs_realtime_pb2.TripUpdate.StopTimeUpdate.SKIPPED
                ):
                    continue
                estimates[(service_date, trip.trip_id, stop.stop_sequence)] = StopEstimate(
                    stop_id=stop.stop_id,
                    arrival_at=datetime.fromtimestamp(stop.arrival.time, UTC),
                )
    except (OSError, URLError, ValueError, TimeoutError, DecodeError) as exc:
        estimates_error = str(exc) or "Feed-ul Trip Updates nu este disponibil."

    return VehicleSnapshot(
        header_time,
        tuple(positions),
        estimates,
        estimates_error,
        estimates_header_time,
    )


def _get_snapshot(now: datetime) -> tuple[VehicleSnapshot | None, str | None]:
    global _cache_at, _cache, _cache_error
    with _cache_lock:
        if time.monotonic() - _cache_at < FEED_CACHE_SECONDS:
            snapshot, error = _cache, _cache_error
        else:
            try:
                snapshot = _download_snapshot()
                if snapshot.header_time > now + MAX_FUTURE_SKEW:
                    raise ValueError("Timestamp-ul feed-ului este în viitor.")
                if now - snapshot.header_time > MAX_FEED_AGE:
                    raise ValueError("Feed-ul Vehicle Positions este prea vechi.")
                error = None
            except (OSError, URLError, ValueError, TimeoutError, DecodeError) as exc:
                snapshot = None
                error = str(exc) or "Feed-ul Vehicle Positions nu este disponibil."
            _cache_at = time.monotonic()
            _cache, _cache_error = snapshot, error
    if snapshot and (now - snapshot.header_time > MAX_FEED_AGE or snapshot.header_time > now + MAX_FUTURE_SKEW):
        return None, "Feed-ul Vehicle Positions nu este actualizat."
    return snapshot, error


def _delay_status(delay_seconds: int | None) -> str:
    if delay_seconds is None:
        return "unknown"
    if delay_seconds <= 180:
        return "on_time"
    if delay_seconds <= MINOR_DELAY_MAX_SECONDS:
        return "minor_delay"
    return "major_delay"


def live_vehicles(session: Session, now: datetime | None = None) -> dict:
    """Return current mapped vehicles; delay is estimated at the next timetable stop."""
    now = now or datetime.now(UTC)
    feed_id = session.scalar(select(func.max(FeedVersion.id)))
    if feed_id is None:
        raise HTTPException(503, "Orarul nu este încărcat.")

    snapshot, error = _get_snapshot(now)
    if snapshot is None:
        return {"updated_at": None, "message": error or "Datele vehiculelor nu sunt disponibile.", "vehicles": []}

    positions = [
        position
        for position in snapshot.positions
        if -MAX_POSITION_AGE <= (now - position.timestamp) <= MAX_POSITION_AGE
    ]
    if not positions:
        return {
            "updated_at": snapshot.header_time,
            "message": "Nu sunt vehicule active în fluxul curent.",
            "vehicles": [],
        }

    estimates_fresh = (
        snapshot.estimates_header_time is not None
        and -MAX_FUTURE_SKEW <= (now - snapshot.estimates_header_time) <= MAX_FEED_AGE
    )

    trip_ids = {position.trip_id for position in positions}
    rows = session.execute(
        select(
            Trip.trip_id,
            Trip.headsign,
            Route.route_id,
            Route.short_name,
            Route.route_type,
            Route.color,
            StopTime.stop_sequence,
            Stop.stop_id,
            Stop.name.label("stop_name"),
            func.coalesce(StopTime.arrival_seconds, StopTime.departure_seconds).label("seconds"),
        )
        .select_from(Trip)
        .join(Route, Route.id == Trip.route_pk)
        .join(StopTime, StopTime.trip_pk == Trip.id)
        .join(Stop, Stop.id == StopTime.stop_pk)
        .where(
            Trip.feed_version_id == feed_id,
            Trip.trip_id.in_(trip_ids),
            Route.route_type.in_((0, 3, 11)),
        )
        .order_by(Trip.trip_id, StopTime.stop_sequence)
    ).all()
    schedules: dict[str, list] = {}
    for row in rows:
        schedules.setdefault(row.trip_id, []).append(row)

    vehicles = []
    stopped_at = gtfs_realtime_pb2.VehiclePosition.STOPPED_AT
    for position in positions:
        trip_stops = schedules.get(position.trip_id)
        if not trip_stops:
            continue
        route = trip_stops[0]
        next_sequence = position.stop_sequence
        if next_sequence is not None and position.current_status == stopped_at:
            next_sequence += 1
        next_stop = next(
            (row for row in trip_stops if next_sequence is None or row.stop_sequence >= next_sequence),
            None,
        )
        delay_seconds = None
        if next_stop and next_stop.seconds is not None:
            estimate = (
                snapshot.estimates.get((position.service_date, position.trip_id, next_stop.stop_sequence))
                if estimates_fresh
                else None
            )
            if estimate and (not estimate.stop_id or estimate.stop_id == next_stop.stop_id):
                scheduled = scheduled_at(position.service_date, next_stop.seconds)
                delay_seconds = round((estimate.arrival_at - scheduled).total_seconds())
        vehicles.append(
            {
                "vehicle_id": position.vehicle_id,
                "trip_id": position.trip_id,
                "route_id": route.route_id,
                "short_name": route.short_name,
                "vehicle_type": vehicle_type(route.route_type),
                "color": route.color,
                "headsign": route.headsign,
                "latitude": position.latitude,
                "longitude": position.longitude,
                "updated_at": position.timestamp,
                "next_stop_id": next_stop.stop_id if next_stop else None,
                "next_stop": next_stop.stop_name if next_stop else None,
                "delay_seconds": delay_seconds,
                "status": _delay_status(delay_seconds),
            }
        )
    vehicles.sort(key=lambda item: (item["short_name"], item["vehicle_id"]))
    message = (
        "Estimările întârzierii nu sunt disponibile; pozițiile sunt live."
        if snapshot.estimates_error or not estimates_fresh
        else None
    )
    return {"updated_at": snapshot.header_time, "message": message, "vehicles": vehicles}
