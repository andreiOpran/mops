"""Delay statistics of a line over a range of service days: per direction
(US-05), by hour of day / day of week (US-07) and their distribution (US-08).

Computed by PostgreSQL from the ix_arrivals_line_stats index alone: a query that
needs another column of the arrivals has to add it there (NFR-04).
"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import and_, extract, func, select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Arrival, Route, Stop, StopTime, Trip
from app.schemas.lines import (
    NO_DATA_MESSAGE,
    DelayBin,
    DirectionPath,
    DirectionStats,
    HourDelay,
    LineDistribution,
    LinePath,
    LinePatterns,
    LineStats,
    PathStop,
    WeekdayDelay,
)
from app.stats import date_range, delay_columns, delay_stats
from app.transit import BUCHAREST, ON_TIME_MAX_SECONDS, ON_TIME_MIN_SECONDS, vehicle_type

router = APIRouter(prefix="/api/lines", tags=["lines"])


@router.get("/{route_id}/stats")
def line_stats(
    route_id: str,
    date_from: date | None = Query(None, description="First service day (default: 6 days before date_to)"),
    date_to: date | None = Query(None, description="Last service day, included (default: today)"),
    session: Session = Depends(get_session),
) -> LineStats:
    """Delay statistics of a line, for each direction."""
    route = _latest_route(session, route_id)
    if route is None:
        raise HTTPException(404, "Linia nu există.")
    date_from, date_to = date_range(date_from, date_to)

    directions = _direction_stats(session, route_id, date_from, date_to)
    return LineStats(
        route_id=route.route_id,
        short_name=route.short_name,
        vehicle_type=vehicle_type(route.route_type),
        color=route.color,
        date_from=date_from,
        date_to=date_to,
        directions=directions,
        message=None if directions else NO_DATA_MESSAGE,
    )


@router.get("/{route_id}/patterns")
def line_patterns(
    route_id: str,
    date_from: date | None = Query(None, description="First service day (default: 6 days before date_to)"),
    date_to: date | None = Query(None, description="Last service day, included (default: today)"),
    session: Session = Depends(get_session),
) -> LinePatterns:
    """Mean delay by hour of the scheduled time (Bucharest) and by day of the
    week of the service day, both directions together."""
    route = _latest_route(session, route_id)
    if route is None:
        raise HTTPException(404, "Linia nu există.")
    date_from, date_to = date_range(date_from, date_to)

    hour = extract("hour", func.timezone(BUCHAREST.key, Arrival.scheduled_at))
    by_hour = _mean_delay_by(session, hour, route_id, date_from, date_to)
    by_weekday = _mean_delay_by(session, extract("isodow", Arrival.service_date), route_id, date_from, date_to)

    hours = [HourDelay(hour=h, **by_hour.get(h, _NO_OBSERVATIONS)) for h in range(24)]
    with_data = [h for h in hours if h.mean_delay_seconds is not None]
    # max() keeps the first of equal values: the earliest hour wins a tie.
    peak = max(with_data, key=lambda h: h.mean_delay_seconds, default=None)
    return LinePatterns(
        route_id=route.route_id,
        short_name=route.short_name,
        vehicle_type=vehicle_type(route.route_type),
        color=route.color,
        date_from=date_from,
        date_to=date_to,
        hours=hours,
        weekdays=[WeekdayDelay(weekday=d, **by_weekday.get(d, _NO_OBSERVATIONS)) for d in range(1, 8)],
        peak_hour=peak.hour if peak else None,
        message=None if with_data else NO_DATA_MESSAGE,
    )


_NO_OBSERVATIONS = {"observation_count": 0, "mean_delay_seconds": None}


def _mean_delay_by(session: Session, bucket, route_id: str, date_from: date, date_to: date) -> dict[int, dict]:
    """Observation count and mean delay per value of `bucket` (an integer expression)."""
    rows = session.execute(
        select(bucket.label("bucket"), func.count().label("observations"), func.avg(Arrival.delay_seconds))
        .where(*_line_arrivals(route_id, date_from, date_to))
        .group_by(bucket)
    )
    return {
        int(bucket_value): {"observation_count": observations, "mean_delay_seconds": float(mean)}
        for bucket_value, observations, mean in rows
    }


# Histogram: 1-minute bins from -10 to +30 min; the tails go into two
# open-ended edge bins so a single 45-minute delay does not stretch the chart.
BIN_SECONDS = 60
FIRST_BIN_MINUTE = -10
LAST_BIN_MINUTE = 30  # the ">= +30 min" bin


@router.get("/{route_id}/distribution")
def line_distribution(
    route_id: str,
    date_from: date | None = Query(None, description="First service day (default: 6 days before date_to)"),
    date_to: date | None = Query(None, description="Last service day, included (default: today)"),
    session: Session = Depends(get_session),
) -> LineDistribution:
    """Delays in 1-minute bins and the share of early / on-time / late
    arrivals, both directions together."""
    route = _latest_route(session, route_id)
    if route is None:
        raise HTTPException(404, "Linia nu există.")
    date_from, date_to = date_range(date_from, date_to)
    arrivals = _line_arrivals(route_id, date_from, date_to)

    delay = Arrival.delay_seconds
    # Minute of the delay, floored (-1 s is in the -1 bin); the edge bins are
    # FIRST_BIN_MINUTE - 1 and LAST_BIN_MINUTE.
    minute = func.least(
        func.greatest(func.floor(delay / float(BIN_SECONDS)), FIRST_BIN_MINUTE - 1), LAST_BIN_MINUTE
    )
    counts = {
        int(bin_minute): count
        for bin_minute, count in session.execute(
            select(minute, func.count()).where(*arrivals).group_by(minute)
        )
    }
    # The categories come from the exact delays: the +3 min bin holds both
    # on-time (180 s) and late (181-239 s) arrivals.
    total, early, on_time = session.execute(
        select(
            func.count(),
            func.count().filter(delay < ON_TIME_MIN_SECONDS),
            func.count().filter(delay.between(ON_TIME_MIN_SECONDS, ON_TIME_MAX_SECONDS)),
        ).where(*arrivals)
    ).one()

    def pct(count: int) -> float:
        return 100 * count / total if total else 0.0

    return LineDistribution(
        route_id=route.route_id,
        short_name=route.short_name,
        vehicle_type=vehicle_type(route.route_type),
        color=route.color,
        date_from=date_from,
        date_to=date_to,
        observation_count=total,
        early_pct=pct(early) if total else None,
        on_time_pct=pct(on_time) if total else None,
        late_pct=pct(total - early - on_time) if total else None,
        bins=[
            DelayBin(
                from_seconds=None if m < FIRST_BIN_MINUTE else m * BIN_SECONDS,
                to_seconds=None if m == LAST_BIN_MINUTE else (m + 1) * BIN_SECONDS,
                count=counts.get(m, 0),
                pct=pct(counts.get(m, 0)),
            )
            for m in range(FIRST_BIN_MINUTE - 1, LAST_BIN_MINUTE + 1)
        ],
        message=None if total else NO_DATA_MESSAGE,
    )


def _line_arrivals(route_id: str, date_from: date, date_to: date) -> list:
    """Filters: the line's arrivals in the range that have a delay."""
    return [
        Arrival.route_id == route_id,
        Arrival.service_date.between(date_from, date_to),
        # Detected but not yet matched to the timetable: no delay to count.
        Arrival.delay_seconds.is_not(None),
    ]


@router.get("/{route_id}/path")
def line_path(route_id: str, response: Response, session: Session = Depends(get_session)) -> LinePath:
    """The stops of each direction in order, from the newest schedule version
    that has the line. One trip per direction stands for it: the one with the
    most stops (short turns and depot runs call at fewer)."""
    route = _latest_route(session, route_id)
    if route is None:
        raise HTTPException(404, "Linia nu există.")
    response.headers["Cache-Control"] = "public, max-age=3600"

    stop_count = func.count(StopTime.stop_sequence)
    trips = session.execute(
        select(Trip.id, Trip.direction_id, Trip.headsign, stop_count.label("stops"))
        .join(StopTime, StopTime.trip_pk == Trip.id)
        .where(Trip.route_pk == route.id)
        .group_by(Trip.id)
        .order_by(Trip.direction_id.asc().nulls_last(), stop_count.desc(), Trip.id)
    ).all()
    longest: dict[int | None, tuple] = {}
    for trip in trips:
        longest.setdefault(trip.direction_id, trip)

    directions = []
    for direction_id, trip in longest.items():
        stops = session.execute(
            select(Stop.stop_id, Stop.name, Stop.lat, Stop.lon)
            .join(StopTime, StopTime.stop_pk == Stop.id)
            .where(StopTime.trip_pk == trip.id)
            .order_by(StopTime.stop_sequence)
        )
        directions.append(
            DirectionPath(
                direction_id=direction_id,
                headsign=trip.headsign,
                stops=[PathStop(stop_id=s.stop_id, name=s.name, lat=s.lat, lon=s.lon) for s in stops],
            )
        )
    return LinePath(route_id=route.route_id, short_name=route.short_name, color=route.color, directions=directions)


def _latest_route(session: Session, route_id: str) -> Route | None:
    """The line as described by the newest schedule version that has it."""
    return session.scalars(
        select(Route)
        .where(Route.route_id == route_id)
        .order_by(Route.feed_version_id.desc())
        .limit(1)
    ).first()


def _direction_stats(
    session: Session, route_id: str, date_from: date, date_to: date
) -> list[DirectionStats]:
    delay = Arrival.delay_seconds
    # Trip codes are only unique inside a schedule version, so the direction
    # comes from the version each arrival was calculated with.
    trip = and_(Trip.feed_version_id == Arrival.feed_version_id, Trip.trip_id == Arrival.trip_id)
    rows = session.execute(
        select(
            Trip.direction_id,
            func.mode().within_group(Trip.headsign).label("headsign"),
            *delay_columns(),
        )
        .select_from(Arrival)
        .outerjoin(Trip, trip)
        .where(
            Arrival.route_id == route_id,
            Arrival.service_date.between(date_from, date_to),
            # Detected but not yet matched to the timetable: no delay to count.
            delay.is_not(None),
        )
        .group_by(Trip.direction_id)
        .order_by(Trip.direction_id.asc().nulls_last())
    )
    return [
        DirectionStats(direction_id=row.direction_id, headsign=row.headsign, **delay_stats(row))
        for row in rows
    ]
