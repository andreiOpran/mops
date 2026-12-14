"""The recorded arrivals as JSON, in pages (US-16, FR-16).

A page continues after the last arrival of the previous one, instead of
skipping a number of rows: every page is as fast as the first, and arrivals
added meanwhile do not shift the pages.
"""

import base64
import binascii
import json
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Arrival, Route, Stop
from app.schemas.arrivals import ArrivalPage, ArrivalRecord
from app.stats import date_range
from app.transit import BUCHAREST

router = APIRouter(prefix="/api/arrivals", tags=["arrivals"])

DEFAULT_PAGE = 100
MAX_PAGE = 1000

# The (service_date, trip_id, stop_sequence) unique index: names one arrival,
# and PostgreSQL reads the pages from it without sorting.
Position = tuple[date, str, int]
POSITION = (Arrival.service_date, Arrival.trip_id, Arrival.stop_sequence)


@router.get("")
def list_arrivals(
    route_id: str | None = Query(None, description="Only this line"),
    stop_id: str | None = Query(None, description="Only this stop (platform)"),
    date_from: date | None = Query(None, description="First service day (default: 6 days before date_to)"),
    date_to: date | None = Query(None, description="Last service day, included (default: today)"),
    limit: int = Query(DEFAULT_PAGE, ge=1, le=MAX_PAGE, description="Arrivals per page"),
    cursor: str | None = Query(None, description="`next_cursor` of the previous page, with the same filters"),
    session: Session = Depends(get_session),
) -> ArrivalPage:
    """Every recorded arrival matching the filters, by service day, trip and
    stop. Repeat the request with `cursor` set to the `next_cursor` received,
    until it is null. For a whole file at once use the CSV export."""
    date_from, date_to = date_range(date_from, date_to)
    after = None if cursor is None else _decode(cursor)
    if route_id is not None and session.scalar(select(Route.id).where(Route.route_id == route_id).limit(1)) is None:
        raise HTTPException(404, "Linia nu există.")
    if stop_id is not None and session.scalar(select(Stop.id).where(Stop.stop_id == stop_id).limit(1)) is None:
        raise HTTPException(404, "Stația nu există.")

    filters = [Arrival.service_date.between(date_from, date_to)]
    if route_id is not None:
        filters.append(Arrival.route_id == route_id)
    if stop_id is not None:
        filters.append(Arrival.stop_id == stop_id)
    if after is not None:
        filters.append(tuple_(*POSITION) > after)
    # One more than the page: tells whether there is a next one.
    found = session.scalars(select(Arrival).where(*filters).order_by(*POSITION).limit(limit + 1)).all()
    page = found[:limit]

    lines = _names(session, Route, Route.route_id, Route.short_name, {a.route_id for a in page})
    stops = _names(session, Stop, Stop.stop_id, Stop.name, {a.stop_id for a in page})
    return ArrivalPage(
        date_from=date_from,
        date_to=date_to,
        items=[
            ArrivalRecord(
                service_date=a.service_date,
                trip_id=a.trip_id,
                route_id=a.route_id,
                route_short_name=lines.get(a.route_id),
                stop_id=a.stop_id,
                stop_name=stops.get(a.stop_id),
                stop_sequence=a.stop_sequence,
                scheduled_at=a.scheduled_at and a.scheduled_at.astimezone(BUCHAREST),
                observed_at=a.observed_at.astimezone(BUCHAREST),
                delay_seconds=a.delay_seconds,
                method=a.method,
                vehicle_id=a.vehicle_id,
            )
            for a in page
        ],
        next_cursor=_encode(page[-1]) if len(found) > limit else None,
    )


def _names(session: Session, model, code, name, codes: set[str]) -> dict[str, str]:
    """GTFS code -> name, from the newest schedule version that has it."""
    rows = session.execute(select(code, name).where(code.in_(codes)).order_by(model.feed_version_id))
    return {key: value for key, value in rows}  # newer versions overwrite older ones


def _encode(arrival: Arrival) -> str:
    position = [arrival.service_date.isoformat(), arrival.trip_id, arrival.stop_sequence]
    return base64.urlsafe_b64encode(json.dumps(position).encode()).decode()


def _decode(cursor: str) -> Position:
    try:
        day, trip_id, sequence = json.loads(base64.b64decode(cursor.encode(), altchars=b"-_", validate=True))
        # PostgreSQL text cannot hold a zero byte
        if type(trip_id) is str and "\0" not in trip_id and type(sequence) is int:
            return date.fromisoformat(day), trip_id, sequence
    except (binascii.Error, ValueError, TypeError):
        pass  # not one of ours
    raise HTTPException(422, "Cursorul nu este valid.")
