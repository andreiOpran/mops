"""When the data was collected: share of each day and gaps (US-09, FR-06)."""

from datetime import UTC, date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.coverage.calculator import Period, daily_uptime, day_bounds, gaps
from app.db import get_session
from app.models import CollectionPeriod
from app.schemas.coverage import CollectionGap, Coverage, DayCoverage
from app.schemas.lines import NO_DATA_MESSAGE
from app.stats import date_range
from app.transit import BUCHAREST

router = APIRouter(prefix="/api/coverage", tags=["coverage"])


@router.get("")
def coverage(
    date_from: date | None = Query(None, description="First day (default: 6 days before date_to)"),
    date_to: date | None = Query(None, description="Last day, included (default: today)"),
    session: Session = Depends(get_session),
) -> Coverage:
    """When the data was collected: the share of each day covered, and the interruptions."""
    date_from, date_to = date_range(date_from, date_to)
    rows = session.scalars(select(CollectionPeriod).order_by(CollectionPeriod.started_at))
    periods = [Period(row.started_at.astimezone(UTC), row.ended_at.astimezone(UTC)) for row in rows]

    uptime = daily_uptime(periods, date_from, date_to)
    range_start, range_end = day_bounds(date_from)[0], day_bounds(date_to)[1]
    return Coverage(
        date_from=date_from,
        date_to=date_to,
        collected_from=periods[0].started_at.astimezone(BUCHAREST) if periods else None,
        collected_until=periods[-1].ended_at.astimezone(BUCHAREST) if periods else None,
        days=[DayCoverage(day=day, uptime_pct=pct) for day, pct in uptime.items()],
        gaps=[
            CollectionGap(
                started_at=gap.started_at.astimezone(BUCHAREST),
                ended_at=gap.ended_at.astimezone(BUCHAREST),
                duration_seconds=int((gap.ended_at - gap.started_at).total_seconds()),
            )
            for gap in gaps(periods)
            if gap.started_at < range_end and gap.ended_at > range_start
        ],
        message=NO_DATA_MESSAGE if all(pct is None for pct in uptime.values()) else None,
    )
