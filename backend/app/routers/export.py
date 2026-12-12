"""CSV export of the recorded arrivals (US-10, FR-15).

The file is streamed: PostgreSQL hands the rows over in batches through a
server-side cursor and they leave in chunks, so the API never holds the whole
export in memory. Rows follow the (service_date, trip_id, stop_sequence)
unique index, so PostgreSQL does not sort them.
"""

import csv
import io
import re
from collections.abc import Iterator
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Arrival, Route, Stop
from app.stats import date_range
from app.transit import BUCHAREST

router = APIRouter(prefix="/api/export", tags=["export"])

# The FR-05 fields, plus the line number and the stop name for readability.
COLUMNS = [
    "service_date",
    "trip_id",
    "route_id",
    "route_short_name",
    "stop_id",
    "stop_name",
    "stop_sequence",
    "scheduled_at",
    "observed_at",
    "delay_seconds",
    "method",
    "vehicle_id",
]
# Without a line or a stop, the whole network: hundreds of thousands of rows a day.
MAX_UNFILTERED_DAYS = 31
FETCH_ROWS = 5000  # rows per batch from the server-side cursor
CHUNK_ROWS = 1000  # rows per chunk sent to the client


@router.get("/arrivals.csv")
def export_arrivals(
    route_id: str | None = Query(None, description="Only this line"),
    stop_id: str | None = Query(None, description="Only this stop"),
    date_from: date | None = Query(None, description="First service day (default: 6 days before date_to)"),
    date_to: date | None = Query(None, description="Last service day, included (default: today)"),
    session: Session = Depends(get_session),
) -> StreamingResponse:
    """Every recorded arrival matching the filters, delay or not (an arrival
    still waiting for its delay, or at the first stop of its trip, has empty
    scheduled_at and delay_seconds). Times are ISO 8601, Bucharest time."""
    date_from, date_to = date_range(date_from, date_to)
    if route_id is None and stop_id is None and (date_to - date_from).days + 1 > MAX_UNFILTERED_DAYS:
        raise HTTPException(
            422, f"Fără linie sau stație, intervalul poate avea cel mult {MAX_UNFILTERED_DAYS} de zile."
        )
    # Checked before streaming: once the first chunk is sent the status is 200.
    if route_id is not None and session.scalar(select(Route.id).where(Route.route_id == route_id).limit(1)) is None:
        raise HTTPException(404, "Linia nu există.")
    if stop_id is not None and session.scalar(select(Stop.id).where(Stop.stop_id == stop_id).limit(1)) is None:
        raise HTTPException(404, "Stația nu există.")

    filters = [Arrival.service_date.between(date_from, date_to)]
    if route_id is not None:
        filters.append(Arrival.route_id == route_id)
    if stop_id is not None:
        filters.append(Arrival.stop_id == stop_id)
    query = (
        select(
            Arrival.service_date,
            Arrival.trip_id,
            Arrival.route_id,
            Arrival.stop_id,
            Arrival.stop_sequence,
            Arrival.scheduled_at,
            Arrival.observed_at,
            Arrival.delay_seconds,
            Arrival.method,
            Arrival.vehicle_id,
        )
        .where(*filters)
        .order_by(Arrival.service_date, Arrival.trip_id, Arrival.stop_sequence)
        .execution_options(yield_per=FETCH_ROWS)
    )
    rows = _csv_chunks(session, query, _route_names(session), _stop_names(session))
    filename = "_".join(["sosiri", *(_safe(v) for v in (route_id, stop_id) if v), str(date_from), str(date_to)])
    return StreamingResponse(
        rows,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}.csv"'},
    )


def _csv_chunks(session: Session, query, route_names: dict[str, str], stop_names: dict[str, str]) -> Iterator[str]:
    """The header, then the rows, CHUNK_ROWS at a time."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)  # RFC 4180: comma, CRLF, quoted when needed
    writer.writerow(COLUMNS)
    count = 0
    for row in session.execute(query):
        writer.writerow(
            [
                row.service_date.isoformat(),
                row.trip_id,
                row.route_id,
                route_names.get(row.route_id, ""),
                row.stop_id,
                stop_names.get(row.stop_id, ""),
                row.stop_sequence,
                _local(row.scheduled_at),
                _local(row.observed_at),
                "" if row.delay_seconds is None else row.delay_seconds,
                row.method,
                row.vehicle_id or "",
            ]
        )
        count += 1
        if count % CHUNK_ROWS == 0:
            yield buffer.getvalue()
            buffer.seek(0)
            buffer.truncate()
    yield buffer.getvalue()


def _local(moment: datetime | None) -> str:
    """ISO 8601 in Bucharest time with its offset (NFR-03), e.g. 2026-12-12T07:58:00+02:00."""
    return "" if moment is None else moment.astimezone(BUCHAREST).isoformat()


def _route_names(session: Session) -> dict[str, str]:
    """route_id -> line number, from the newest schedule version that has the line."""
    rows = session.execute(select(Route.route_id, Route.short_name).order_by(Route.feed_version_id))
    return {route_id: name for route_id, name in rows}  # newer versions overwrite older ones


def _stop_names(session: Session) -> dict[str, str]:
    """stop_id -> stop name, from the newest schedule version that has the stop."""
    rows = session.execute(select(Stop.stop_id, Stop.name).order_by(Stop.feed_version_id))
    return {stop_id: name for stop_id, name in rows}  # newer versions overwrite older ones


def _safe(value: str) -> str:
    """A filter value as it can appear in a file name."""
    return re.sub(r"[^A-Za-z0-9._-]", "-", value)
