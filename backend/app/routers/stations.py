"""Stations: the platforms of one place together (see app/stations.py).

A station's statistics cover every platform, one row per line and direction,
so a traveller sees both directions of a line at the place, whichever side of
the street they stand on.
"""

from datetime import date, time

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.db import get_session
from app.live_arrivals import station_arrivals as get_live_arrivals
from app.models import Arrival, FeedVersion, Route, Stop, StopTime, Trip
from app.routers.stops import NO_OBSERVATIONS, _check_time_window, _in_time_window, _latest_routes, _stats_or_empty
from app.schemas.lines import NO_DATA_MESSAGE
from app.schemas.stations import LiveStationArrivals, PlatformInfo, StationLineStats, StationPoint, StationStats
from app.stations import Station, stations
from app.stats import date_range, delay_columns
from app.transit import METRO, vehicle_type

router = APIRouter(prefix="/api/stations", tags=["stations"])


def point(station: Station) -> StationPoint:
    return StationPoint(
        station_id=station.station_id,
        name=station.name,
        description=station.description,
        lat=station.lat,
        lon=station.lon,
        platform_count=len(station.platforms),
    )


@router.get("")
def list_stations(response: Response, session: Session = Depends(get_session)) -> list[StationPoint]:
    """Every station of the latest schedule version, for the map. Changes only
    with a new timetable: cacheable."""
    response.headers["Cache-Control"] = "public, max-age=3600"
    return [point(s) for s in stations(session)]


@router.get("/{station_id}/stats")
def station_stats(
    station_id: str,
    date_from: date | None = Query(None, description="First service day (default: 6 days before date_to)"),
    date_to: date | None = Query(None, description="Last service day, included (default: today)"),
    time_from: time | None = Query(None, description="Start of the scheduled time window (HH:MM), included"),
    time_to: time | None = Query(
        None, description="End of the scheduled time window (HH:MM), excluded; before time_from = past midnight"
    ),
    session: Session = Depends(get_session),
) -> StationStats:
    """Delay statistics of a station (all its platforms), for each line and direction."""
    station = next((s for s in stations(session) if s.station_id == station_id), None)
    if station is None:
        raise HTTPException(404, "Stația nu există.")
    date_from, date_to = date_range(date_from, date_to)
    _check_time_window(time_from, time_to)

    filters = [
        Arrival.stop_id.in_(station.stop_ids),
        Arrival.service_date.between(date_from, date_to),
        # Detected but not yet matched to the timetable: no delay to count.
        Arrival.delay_seconds.is_not(None),
    ]
    if time_from is not None and time_to is not None:
        filters.append(_in_time_window(time_from, time_to))

    lines = _line_stats(session, station, filters)
    return StationStats(
        station_id=station.station_id,
        name=station.name,
        description=station.description,
        lat=station.lat,
        lon=station.lon,
        date_from=date_from,
        date_to=date_to,
        time_from=time_from,
        time_to=time_to,
        lines=lines,
        platforms=[PlatformInfo(stop_id=p.stop_id, name=p.name, description=p.description) for p in station.platforms],
        message=None if any(line.observation_count for line in lines) else NO_DATA_MESSAGE,
    )


@router.get("/{station_id}/arrivals", response_model=LiveStationArrivals)
def live_station_arrivals(
    station_id: str,
    response: Response,
    session: Session = Depends(get_session),
) -> LiveStationArrivals:
    """Upcoming arrivals at a station, with a scheduled-time fallback (US-11)."""
    response.headers["Cache-Control"] = "no-store"
    return get_live_arrivals(session, station_id)


Key = tuple[str, int | None]  # (route_id, direction_id)


def _line_stats(session: Session, station: Station, filters: list) -> list[StationLineStats]:
    """Every line and direction observed at the station, plus the ones the
    timetable sends there."""
    # Trip codes are only unique inside a schedule version: the direction and
    # headsign come from the version each arrival was calculated with.
    trip = and_(Trip.feed_version_id == Arrival.feed_version_id, Trip.trip_id == Arrival.trip_id)
    observed = {
        (row.route_id, row.direction_id): row
        for row in session.execute(
            select(
                Arrival.route_id,
                Trip.direction_id,
                func.mode().within_group(Trip.headsign).label("headsign"),
                *delay_columns(),
            )
            .select_from(Arrival)
            .outerjoin(Trip, trip)
            .where(*filters)
            .group_by(Arrival.route_id, Trip.direction_id)
        )
    }
    scheduled = _scheduled(session, station)
    routes = _latest_routes(session, {route_id for route_id, _ in observed.keys() | scheduled.keys()})

    lines = []
    for key in observed.keys() | scheduled.keys():
        route_id, direction_id = key
        route = routes.get(route_id)
        row = observed.get(key)
        lines.append(
            StationLineStats(
                route_id=route_id,
                short_name=route.short_name if route else route_id,
                vehicle_type=vehicle_type(route.route_type) if route else "other",
                color=route.color if route else None,
                direction_id=direction_id,
                headsign=(row.headsign if row else None) or scheduled.get(key),
                **(_stats_or_empty(row) if row else NO_OBSERVATIONS),
            )
        )
    lines.sort(
        key=lambda line: (
            line.observation_count == 0,
            len(line.short_name),
            line.short_name,
            line.direction_id if line.direction_id is not None else 99,
        )
    )
    return lines


def _scheduled(session: Session, station: Station) -> dict[Key, str | None]:
    """Surface lines and directions whose trips call at any platform of the
    station in the latest schedule version, with their most common headsign."""
    feed_id = session.scalar(select(func.max(FeedVersion.id)))
    rows = session.execute(
        select(Route.route_id, Trip.direction_id, func.mode().within_group(Trip.headsign))
        .select_from(StopTime)
        .join(Stop, Stop.id == StopTime.stop_pk)
        .join(Trip, Trip.id == StopTime.trip_pk)
        .join(Route, Route.id == Trip.route_pk)
        .where(Stop.feed_version_id == feed_id, Stop.stop_id.in_(station.stop_ids), Route.route_type != METRO)
        .group_by(Route.route_id, Trip.direction_id)
    )
    return {(route_id, direction_id): headsign for route_id, direction_id, headsign in rows}
