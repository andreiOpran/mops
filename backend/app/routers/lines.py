"""Delay statistics of a line over a range of service days: per direction
(US-05) and by hour of day / day of week (US-07).

Computed by PostgreSQL on the (route_id, service_date) index.
"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, extract, func, select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Arrival, Route, Trip
from app.schemas.lines import (
    NO_DATA_MESSAGE,
    DirectionStats,
    HourDelay,
    LinePatterns,
    LineStats,
    WeekdayDelay,
)
from app.stats import date_range, delay_columns, delay_stats
from app.transit import BUCHAREST, vehicle_type

router = APIRouter(prefix="/api/lines", tags=["lines"])


@router.get("/{route_id}/stats")
def line_stats(
    route_id: str,
    date_from: date | None = Query(None, description="First service day (default: 6 days before date_to)"),
    date_to: date | None = Query(None, description="Last service day, included (default: today)"),
    session: Session = Depends(get_session),
) -> LineStats:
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
        .where(
            Arrival.route_id == route_id,
            Arrival.service_date.between(date_from, date_to),
            Arrival.delay_seconds.is_not(None),
        )
        .group_by(bucket)
    )
    return {
        int(bucket_value): {"observation_count": observations, "mean_delay_seconds": float(mean)}
        for bucket_value, observations, mean in rows
    }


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
