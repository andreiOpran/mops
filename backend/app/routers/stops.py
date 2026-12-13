"""Delay statistics of a stop, total and per serving line (US-06, FR-09).

Optionally restricted to a time window of the day, on the scheduled time in
Bucharest: a commuter asking about 07:00-09:00 means the vehicles due then,
even when they come a few minutes late.
"""

from datetime import date, time

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import Time, and_, cast, func, or_, select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Arrival, FeedVersion, Route, Stop, StopTime, Trip
from app.stations import served_by_surface_transport
from app.schemas.lines import NO_DATA_MESSAGE
from app.schemas.stops import DelayStats, MapStop, StopLineStats, StopStats
from app.stats import date_range, delay_columns, delay_stats
from app.transit import BUCHAREST, METRO, vehicle_type

router = APIRouter(prefix="/api/stops", tags=["stops"])

NO_OBSERVATIONS = {
    "observation_count": 0,
    "mean_delay_seconds": None,
    "median_delay_seconds": None,
    "p90_delay_seconds": None,
    "on_time_pct": None,
}


@router.get("")
def list_stops(response: Response, session: Session = Depends(get_session)) -> list[MapStop]:
    """Every stop served by a bus, tram or trolleybus in the latest schedule
    version, for the map. Changes only with a new timetable: cacheable."""
    response.headers["Cache-Control"] = "public, max-age=3600"
    feed_id = session.scalar(select(func.max(FeedVersion.id)))
    if feed_id is None:
        return []
    stops = session.scalars(
        select(Stop).where(Stop.feed_version_id == feed_id, served_by_surface_transport()).order_by(Stop.stop_id)
    )
    return [
        MapStop(stop_id=s.stop_id, name=s.name, description=s.description, lat=s.lat, lon=s.lon) for s in stops
    ]


@router.get("/{stop_id}/stats")
def stop_stats(
    stop_id: str,
    date_from: date | None = Query(None, description="First service day (default: 6 days before date_to)"),
    date_to: date | None = Query(None, description="Last service day, included (default: today)"),
    time_from: time | None = Query(None, description="Start of the scheduled time window (HH:MM), included"),
    time_to: time | None = Query(
        None, description="End of the scheduled time window (HH:MM), excluded; before time_from = past midnight"
    ),
    session: Session = Depends(get_session),
) -> StopStats:
    """Delay statistics of one platform, in total and for each line."""
    stop = _latest_stop(session, stop_id)
    if stop is None:
        raise HTTPException(404, "Stația nu există.")
    date_from, date_to = date_range(date_from, date_to)
    _check_time_window(time_from, time_to)

    filters = [
        Arrival.stop_id == stop_id,
        Arrival.service_date.between(date_from, date_to),
        # Detected but not yet matched to the timetable: no delay to count.
        Arrival.delay_seconds.is_not(None),
    ]
    if time_from is not None and time_to is not None:
        filters.append(_in_time_window(time_from, time_to))

    total = session.execute(select(*delay_columns()).select_from(Arrival).where(*filters)).one()
    return StopStats(
        stop_id=stop.stop_id,
        name=stop.name,
        description=stop.description,
        date_from=date_from,
        date_to=date_to,
        time_from=time_from,
        time_to=time_to,
        total=DelayStats(**_stats_or_empty(total)),
        lines=_line_stats(session, stop, filters),
        message=None if total.observations else NO_DATA_MESSAGE,
    )


def _latest_stop(session: Session, stop_id: str) -> Stop | None:
    """The stop as described by the newest schedule version that has it."""
    return session.scalars(
        select(Stop).where(Stop.stop_id == stop_id).order_by(Stop.feed_version_id.desc()).limit(1)
    ).first()


def _check_time_window(time_from: time | None, time_to: time | None) -> None:
    if (time_from is None) != (time_to is None):
        raise HTTPException(422, "time_from și time_to se dau împreună.")
    # The window is in Bucharest time: an offset ("07:00Z") cannot be compared
    # with it, and Python refuses to compare times with and without one.
    if any(value is not None and value.tzinfo is not None for value in (time_from, time_to)):
        raise HTTPException(422, "Orele se dau fără fus orar (ora Bucureștiului).")
    if time_from is not None and time_from == time_to:
        raise HTTPException(422, "time_from și time_to trebuie să fie diferite.")


def _in_time_window(time_from: time, time_to: time):
    """Scheduled local time in [time_from, time_to), wrapping past midnight."""
    local = cast(func.timezone(BUCHAREST.key, Arrival.scheduled_at), Time)
    if time_from < time_to:
        return and_(local >= time_from, local < time_to)
    return or_(local >= time_from, local < time_to)


def _stats_or_empty(row) -> dict:
    return delay_stats(row) if row.observations else NO_OBSERVATIONS


def _line_stats(session: Session, stop: Stop, filters: list) -> list[StopLineStats]:
    """Every line observed here in the range, plus the ones the timetable sends here."""
    # Trip codes are only unique inside a schedule version: the headsign comes
    # from the version each arrival was calculated with.
    trip = and_(Trip.feed_version_id == Arrival.feed_version_id, Trip.trip_id == Arrival.trip_id)
    observed = {
        row.route_id: row
        for row in session.execute(
            select(
                Arrival.route_id,
                func.mode().within_group(Trip.headsign).label("headsign"),
                *delay_columns(),
            )
            .select_from(Arrival)
            .outerjoin(Trip, trip)
            .where(*filters)
            .group_by(Arrival.route_id)
        )
    }
    scheduled = _scheduled_lines(session, stop)
    routes = _latest_routes(session, observed.keys() | scheduled.keys())

    lines = []
    for route_id in observed.keys() | scheduled.keys():
        route = routes.get(route_id)
        row = observed.get(route_id)
        lines.append(
            StopLineStats(
                route_id=route_id,
                short_name=route.short_name if route else route_id,
                vehicle_type=vehicle_type(route.route_type) if route else "other",
                color=route.color if route else None,
                headsign=(row.headsign if row else None) or scheduled.get(route_id),
                **(_stats_or_empty(row) if row else NO_OBSERVATIONS),
            )
        )
    lines.sort(key=lambda line: (line.observation_count == 0, len(line.short_name), line.short_name))
    return lines


def _scheduled_lines(session: Session, stop: Stop) -> dict[str, str | None]:
    """Surface lines whose trips call at the stop in its schedule version, with
    their most common headsign there."""
    rows = session.execute(
        select(Route.route_id, func.mode().within_group(Trip.headsign))
        .select_from(StopTime)
        .join(Trip, Trip.id == StopTime.trip_pk)
        .join(Route, Route.id == Trip.route_pk)
        .where(StopTime.stop_pk == stop.id, Route.route_type != METRO)
        .group_by(Route.route_id)
    )
    return {route_id: headsign for route_id, headsign in rows}


def _latest_routes(session: Session, route_ids: set[str]) -> dict[str, Route]:
    """Each line as described by the newest schedule version that has it."""
    if not route_ids:
        return {}
    routes: dict[str, Route] = {}
    for route in session.scalars(
        select(Route)
        .where(Route.route_id.in_(route_ids))
        .order_by(Route.route_id, Route.feed_version_id.desc())
    ):
        routes.setdefault(route.route_id, route)
    return routes
