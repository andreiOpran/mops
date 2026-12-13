"""When the collector worked and when it did not (US-09).

The collector (T-01) logs every request in polls/YYYY-MM-DD.jsonl. Successful
requests at most MAX_POLL_INTERVAL apart form one period of collection; the
time between two periods is a gap in the data.

Only Vehicle Positions count: the arrivals are detected from them.
"""

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from itertools import pairwise
from pathlib import Path

from app.transit import BUCHAREST

FEED = "vehiclePositions"
# The feed answered: with new data, or that nothing had changed.
SUCCESSFUL = {"saved", "not_modified"}

# The collector polls every 15 s, so one or two failed requests are not a gap.
MAX_POLL_INTERVAL = timedelta(seconds=60)
# Shorter gaps lower the daily uptime but are not listed.
LISTED_GAP = timedelta(minutes=5)


@dataclass(frozen=True)
class Period:
    """Times in UTC: Python subtracts two Bucharest times by the clock on the
    wall, ignoring the hour added or removed when the clock changes."""

    started_at: datetime
    ended_at: datetime


def successful_polls(folder: Path) -> list[datetime]:
    """The times of the successful requests in the collector's logs, in order."""
    times = []
    for path in folder.glob("*.jsonl"):
        with open(path) as log:
            for line in log:
                try:
                    poll = json.loads(line)
                except json.JSONDecodeError:
                    continue  # cut short: being written, or the collector was stopped
                if poll["feed"] == FEED and poll["outcome"] in SUCCESSFUL:
                    times.append(datetime.fromisoformat(poll["t"]))
    return sorted(times)


def collection_periods(polls: Iterable[datetime]) -> list[Period]:
    """Group successful polls, given in time order, into periods of collection."""
    periods: list[Period] = []
    for poll in polls:
        if periods and poll - periods[-1].ended_at <= MAX_POLL_INTERVAL:
            periods[-1] = Period(periods[-1].started_at, poll)
        else:
            periods.append(Period(poll, poll))
    return periods


def gaps(periods: Sequence[Period]) -> list[Period]:
    """The gaps between periods that are long enough to be listed."""
    between = (Period(before.ended_at, after.started_at) for before, after in pairwise(periods))
    return [gap for gap in between if gap.ended_at - gap.started_at > LISTED_GAP]


def daily_uptime(periods: Sequence[Period], date_from: date, date_to: date) -> dict[date, float | None]:
    """Share of each Bucharest day (0-100) in which the collection worked.

    The last day counts up to the last poll: the rest is not known yet. Days
    entirely before the first poll or after the last one are None.
    """
    days = [date_from + timedelta(days=n) for n in range((date_to - date_from).days + 1)]
    return {day: _uptime(periods, day) for day in days}


def _uptime(periods: Sequence[Period], day: date) -> float | None:
    start, end = day_bounds(day)
    if not periods or end <= periods[0].started_at or start >= periods[-1].ended_at:
        return None
    end = min(end, periods[-1].ended_at)
    collected = sum(
        (max(min(p.ended_at, end) - max(p.started_at, start), timedelta()) for p in periods),
        timedelta(),
    )
    return 100 * collected / (end - start)


def day_bounds(day: date) -> tuple[datetime, datetime]:
    """Start and end of a Bucharest day, in UTC (a day can have 23 or 25 hours)."""
    start, end = (datetime.combine(d, time(), BUCHAREST) for d in (day, day + timedelta(days=1)))
    return start.astimezone(UTC), end.astimezone(UTC)
