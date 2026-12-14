"""Bring the database up to date from the collector's archive (T-08).

    python -m app.daily <archive> [--days 3]

<archive> is the collector's data folder (static/, raw/, polls/). One run:

1. updates the data coverage (US-09);
2. imports the new timetables (US-01);
3. detects the arrivals (US-02) and computes the delays (US-03) of every
   finished day that was not processed yet, oldest first.

The archive has one folder per UTC day, so a day is finished at 00:00 UTC. Only
the last --days days are looked at; use a larger value once for older data.
Safe to run as often as needed: without a new day it takes a few seconds.
Exit code 0 = success, 1 = error (the next run tries again).
"""

import argparse
import sys
import traceback
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.arrivals.cli import main as detect_arrivals
from app.coverage.cli import main as update_coverage
from app.delays.calculator import compute_delays
from app.gtfs.cli import archives_oldest_first, import_one
from app.models import ProcessedDay

SessionFactory = Callable[[], Session]


def main(
    argv: Sequence[str] | None = None,
    session_factory: SessionFactory | None = None,
    now: datetime | None = None,
) -> int:
    args = _parser().parse_args(argv)
    timetables = archives_oldest_first(args.archive / "static")
    if not timetables:
        print(f"error: no timetable (*.zip) in {args.archive / 'static'}", file=sys.stderr)
        return 1

    if session_factory is None:
        from app.db import SessionLocal

        session_factory = SessionLocal
    today = (now or datetime.now(UTC)).date()

    # Reports its own problems; the days can be processed without it.
    update_coverage([str(args.archive / "polls")], session_factory)

    # A delay is never changed once computed: if a timetable can't be imported,
    # no day is processed until it is fixed.
    for timetable in timetables:
        try:
            print(import_one(session_factory, timetable), flush=True)
        except Exception:
            return _failed(f"could not import {timetable.name}")

    days = _days_to_process(session_factory, args.archive, today, args.days)
    if not days:
        print("no new day to process")
    for day in days:
        print(f"processing {day}", flush=True)
        try:
            _process(session_factory, args.archive, day)
        except Exception:
            return _failed(f"could not process {day}")
    if days:
        try:
            _vacuum(session_factory)
        except Exception:
            return _failed("could not vacuum the arrivals: the statistics are slower until the next day")
    return 0


def _days_to_process(session_factory: SessionFactory, archive: Path, today: date, limit: int) -> list[date]:
    """The finished days with snapshots that were not processed yet, oldest first."""
    days = [today - timedelta(days=n) for n in range(limit, 0, -1)]
    with session_factory() as session:
        return [day for day in days if _has_snapshots(_positions(archive, day)) and not session.get(ProcessedDay, day)]


def _process(session_factory: SessionFactory, archive: Path, day: date) -> None:
    command = [str(_positions(archive, day)), "--save"]
    updates = archive / "raw" / "tripUpdates" / str(day)
    if _has_snapshots(updates):
        command += ["--trip-updates", str(updates)]
    detect_arrivals(command, session_factory)

    # The day is marked together with its delays: if they fail, the next run
    # goes through it again (arrivals already stored are kept).
    with session_factory() as session, session.begin():
        stats = compute_delays(session)
        session.merge(ProcessedDay(day=day))
    print(
        f"{stats.updated} delays computed, {stats.first_stop} at the first stop, "
        f"{stats.unmatched} without a match in the timetable",
        flush=True,
    )


def _vacuum(session_factory: SessionFactory) -> None:
    """Let the statistics of the new days be read from the indexes alone.

    PostgreSQL would do it by itself only after millions of new arrivals.
    """
    with session_factory() as session:
        engine = session.get_bind().engine
    # not allowed inside a transaction
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.execute(text("VACUUM (ANALYZE) arrivals"))


def _positions(archive: Path, day: date) -> Path:
    return archive / "raw" / "vehiclePositions" / str(day)


def _has_snapshots(folder: Path) -> bool:
    return any(folder.rglob("*.pb.gz"))


def _failed(message: str) -> int:
    traceback.print_exc()
    print(f"error: {message}", file=sys.stderr, flush=True)
    return 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.daily",
        description="Process the finished days of the collector's archive that were not processed yet.",
    )
    parser.add_argument("archive", type=Path, help="the collector's data folder (static/, raw/, polls/)")
    parser.add_argument("--days", type=int, default=3, help="how many days back to look (default: 3)")
    return parser
