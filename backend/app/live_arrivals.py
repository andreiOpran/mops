"""Live and scheduled arrivals for a station (US-11)."""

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
from app.models import FeedVersion, Route, Service, ServiceException, Stop, StopTime, Trip
from app.stations import Station, stations as get_stations
from app.transit import BUCHAREST, ON_TIME_MAX_SECONDS, ON_TIME_MIN_SECONDS, vehicle_type

TRIP_UPDATES_URL = "https://gtfs.tpbi.ro/api/gtfs-rt/tripUpdates"
FETCH_TIMEOUT_SECONDS = 4
FEED_CACHE_SECONDS = 15
MAX_FEED_AGE = timedelta(minutes=2)
ARRIVAL_WINDOW = timedelta(minutes=90)
MAX_ARRIVALS = 30


@dataclass(frozen=True)
class TripEstimate:
    service_date: date
    trip_id: str
    stop_id: str
    stop_sequence: int
    arrival_at: datetime


@dataclass(frozen=True)
class FeedSnapshot:
    header_time: datetime
    estimates: dict[tuple[date, str, int], TripEstimate]


_cache_lock = threading.Lock()
_feed_cache_at = 0.0
_feed_cache: FeedSnapshot | None = None
_feed_cache_error: str | None = None


def _download_feed() -> FeedSnapshot:
    request = Request(TRIP_UPDATES_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(request, timeout=FETCH_TIMEOUT_SECONDS) as response:
        data = response.read()
    message = gtfs_realtime_pb2.FeedMessage()
    message.ParseFromString(data)
    if not message.header.timestamp:
        raise ValueError("Feed-ul Trip Updates nu are timestamp.")
    header_time = datetime.fromtimestamp(message.header.timestamp, UTC)
    estimates: dict[tuple[date, str, int], TripEstimate] = {}
    for entity in message.entity:
        if not entity.HasField("trip_update"):
            continue
        trip = entity.trip_update.trip
        if not trip.trip_id or not trip.start_date:
            continue
        service_date = datetime.strptime(trip.start_date, "%Y%m%d").date()
        for stop in entity.trip_update.stop_time_update:
            if not stop.HasField("stop_sequence") or not stop.HasField("arrival") or not stop.arrival.time:
                continue
            if stop.schedule_relationship == gtfs_realtime_pb2.TripUpdate.StopTimeUpdate.SKIPPED:
                continue
            estimate = TripEstimate(
                service_date=service_date,
                trip_id=trip.trip_id,
                stop_id=stop.stop_id,
                stop_sequence=stop.stop_sequence,
                arrival_at=datetime.fromtimestamp(stop.arrival.time, UTC),
            )
            estimates[(service_date, trip.trip_id, stop.stop_sequence)] = estimate
    return FeedSnapshot(header_time=header_time, estimates=estimates)


def _get_feed(now: datetime) -> tuple[FeedSnapshot | None, str | None]:
    """Fetch once per 15 seconds across all station requests; reject stale feeds."""
    global _feed_cache_at, _feed_cache, _feed_cache_error
    with _cache_lock:
        if time.monotonic() - _feed_cache_at < FEED_CACHE_SECONDS:
            snapshot, error = _feed_cache, _feed_cache_error
        else:
            try:
                snapshot = _download_feed()
                if snapshot.header_time > now + timedelta(seconds=30):
                    raise ValueError("Timestamp-ul feed-ului este în viitor.")
                if now - snapshot.header_time > MAX_FEED_AGE:
                    raise ValueError("Feed-ul Trip Updates este prea vechi.")
                error = None
            except (OSError, URLError, ValueError, TimeoutError, DecodeError) as exc:
                snapshot = None
                error = str(exc) or "Feed-ul Trip Updates nu este disponibil."
            _feed_cache_at = time.monotonic()
            _feed_cache, _feed_cache_error = snapshot, error
    if snapshot and now - snapshot.header_time > MAX_FEED_AGE:
        return None, "Feed-ul Trip Updates este prea vechi."
    return snapshot, error


def _active_services(session: Session, feed_id: int, service_date: date) -> set[int]:
    weekday = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")[
        service_date.weekday()
    ]
    services = session.scalars(
        select(Service).where(
            Service.feed_version_id == feed_id,
            Service.start_date <= service_date,
            Service.end_date >= service_date,
        )
    ).all()
    active = {service.id for service in services if getattr(service, weekday)}
    exceptions = session.execute(
        select(ServiceException.service_pk, ServiceException.exception_type)
        .join(Service, Service.id == ServiceException.service_pk)
        .where(Service.feed_version_id == feed_id, ServiceException.date == service_date)
    )
    for service_pk, exception_type in exceptions:
        if exception_type == 1:
            active.add(service_pk)
        elif exception_type == 2:
            active.discard(service_pk)
    return active


def _scheduled_trips(session: Session, station: Station, now: datetime, feed_id: int) -> list[dict]:
    rows: list[dict] = []
    horizon = now + ARRIVAL_WINDOW
    # GTFS trips after midnight can still belong to the previous service day.
    service_dates = (now.astimezone(BUCHAREST).date(), now.astimezone(BUCHAREST).date() - timedelta(days=1))
    for service_date in service_dates:
        active = _active_services(session, feed_id, service_date)
        if not active:
            continue
        service_start = scheduled_at(service_date, 0)
        min_seconds = max(0, int((now - timedelta(minutes=90) - service_start).total_seconds()))
        max_seconds = int((horizon - service_start).total_seconds())
        if max_seconds < min_seconds:
            continue
        seconds = func.coalesce(StopTime.arrival_seconds, StopTime.departure_seconds)
        stmt = (
            select(
                StopTime.stop_sequence,
                Stop.stop_id,
                Trip.trip_id,
                Trip.headsign,
                Trip.direction_id,
                Route.route_id,
                Route.short_name,
                Route.route_type,
                Route.color,
                seconds.label("seconds"),
            )
            .select_from(StopTime)
            .join(Stop, Stop.id == StopTime.stop_pk)
            .join(Trip, Trip.id == StopTime.trip_pk)
            .join(Route, Route.id == Trip.route_pk)
            .where(
                Stop.feed_version_id == feed_id,
                Stop.stop_id.in_(station.stop_ids),
                Trip.service_pk.in_(active),
                Route.route_type.in_((0, 3, 11)),
                seconds.between(min_seconds, max_seconds),
            )
        )
        for row in session.execute(stmt):
            scheduled = scheduled_at(service_date, row.seconds)
            if now - timedelta(minutes=90) <= scheduled <= horizon:
                rows.append(
                    {
                        "service_date": service_date,
                        "trip_id": row.trip_id,
                        "stop_sequence": row.stop_sequence,
                        "stop_id": row.stop_id,
                        "route_id": row.route_id,
                        "short_name": row.short_name,
                        "vehicle_type": vehicle_type(row.route_type),
                        "color": row.color,
                        "headsign": row.headsign,
                        "direction_id": row.direction_id,
                        "scheduled_at": scheduled,
                    }
                )
    return rows


def station_arrivals(session: Session, station_id: str, now: datetime | None = None) -> dict:
    """Upcoming arrivals at a grouped station, using live estimates or a clear schedule fallback."""
    now = now or datetime.now(UTC)
    station = next((item for item in get_stations(session) if item.station_id == station_id), None)
    if station is None:
        raise HTTPException(404, "Stația nu există.")
    feed_id = session.scalar(select(func.max(FeedVersion.id)))
    if feed_id is None:
        raise HTTPException(503, "Orarul nu este încărcat.")
    snapshot, feed_error = _get_feed(now)
    scheduled = _scheduled_trips(session, station, now, feed_id)
    arrivals = []
    for trip in scheduled:
        key = (trip["service_date"], trip["trip_id"], trip["stop_sequence"])
        estimate = snapshot.estimates.get(key) if snapshot else None
        # A stop id mismatch means this GTFS-RT sequence belongs to another
        # timetable version; never attach its prediction to the wrong platform.
        if estimate and estimate.stop_id and estimate.stop_id != trip["stop_id"]:
            estimate = None
        estimated_at = estimate.arrival_at if estimate else trip["scheduled_at"]
        if not now <= estimated_at <= now + ARRIVAL_WINDOW:
            continue
        delay = round((estimated_at - trip["scheduled_at"]).total_seconds())
        status = "early" if delay < ON_TIME_MIN_SECONDS else "on_time" if delay <= ON_TIME_MAX_SECONDS else "late"
        arrivals.append(
            {
                "route_id": trip["route_id"],
                "short_name": trip["short_name"],
                "vehicle_type": trip["vehicle_type"],
                "color": trip["color"],
                "headsign": trip["headsign"],
                "direction_id": trip["direction_id"],
                "stop_id": trip["stop_id"],
                "scheduled_at": trip["scheduled_at"],
                "estimated_at": estimated_at,
                "delay_seconds": delay,
                "status": status,
                "source": "realtime" if estimate else "schedule",
            }
        )
    arrivals.sort(key=lambda item: (item["estimated_at"], item["short_name"], item["direction_id"] or 0))
    mode = "realtime" if snapshot else "schedule"
    return {
        "station_id": station.station_id,
        "name": station.name,
        "mode": mode,
        "updated_at": snapshot.header_time if snapshot else None,
        "message": None if snapshot else f"Datele live nu sunt disponibile; se afișează orarul. ({feed_error})",
        "arrivals": arrivals[:MAX_ARRIVALS],
    }
