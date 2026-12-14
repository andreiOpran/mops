"""Delay statistics shared by the line (US-05) and stop (US-06) endpoints."""

from datetime import date, timedelta

from fastapi import HTTPException, Response
from sqlalchemy import func

from app.models import Arrival
from app.transit import ON_TIME_MAX_SECONDS, ON_TIME_MIN_SECONDS, today

DEFAULT_RANGE_DAYS = 7
# Every request sorts all arrivals in the range (median, p90): cap it at a year.
MAX_RANGE_DAYS = 366
# Without a line or a stop, the whole network: hundreds of thousands of arrivals a day.
MAX_NETWORK_DAYS = 31


def keep_in_browser(response: Response) -> None:
    """Route dependency: going back to a page does not compute it again.

    Only for a few minutes, because new delays are added once a day.
    """
    response.headers["Cache-Control"] = "public, max-age=300"


def date_range(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    """The requested service days, defaulting to the last 7 days."""
    date_to = date_to or today()
    date_from = date_from or date_to - timedelta(days=DEFAULT_RANGE_DAYS - 1)
    if date_from > date_to:
        raise HTTPException(422, "date_from trebuie să fie cel mult date_to.")
    if (date_to - date_from).days + 1 > MAX_RANGE_DAYS:
        raise HTTPException(422, f"Intervalul poate avea cel mult {MAX_RANGE_DAYS} de zile.")
    return date_from, date_to


def delay_columns() -> list:
    """Aggregates over Arrival.delay_seconds, read back by `delay_stats`."""
    delay = Arrival.delay_seconds
    return [
        func.count().label("observations"),
        func.avg(delay).label("mean"),
        func.percentile_cont(0.5).within_group(delay).label("median"),
        func.percentile_cont(0.9).within_group(delay).label("p90"),
        func.count().filter(delay.between(ON_TIME_MIN_SECONDS, ON_TIME_MAX_SECONDS)).label("on_time"),
    ]


def delay_stats(row) -> dict:
    """The fields of a statistics schema, from a row selected with `delay_columns`.

    Assumes at least one observation (avg and percentiles are NULL otherwise).
    """
    return {
        "observation_count": row.observations,
        "mean_delay_seconds": float(row.mean),
        "median_delay_seconds": row.median,
        "p90_delay_seconds": row.p90,
        "on_time_pct": 100 * row.on_time / row.observations,
    }
