"""Replay archived snapshots through the arrival detector (US-02a, US-02b)
and the departure detector (US-17).

    python -m app.arrivals <folder> [--trip-updates <folder>] [--csv arrivals.csv] [--save] [--max-age SECONDS]

<folder> is any part of the collector archive (T-01):
raw/vehiclePositions, one day (raw/vehiclePositions/2026-11-16) or one hour.
Snapshots are read from all subfolders in time order: the file names are
UTC timestamps (YYYYMMDDTHHMMSSZ.pb.gz), so name order = time order.

--trip-updates: the same part of raw/tripUpdates. The stops a vehicle skipped
between two positions then get their time from the latest estimate.
"""

import argparse
import csv
import sys
from collections import Counter, deque
from collections.abc import Callable, Sequence
from datetime import timedelta
from pathlib import Path

from google.protobuf.message import DecodeError
from sqlalchemy.orm import Session

from app.arrivals.detector import Arrival, ArrivalDetector
from app.arrivals.feed import read_snapshot, read_trip_updates
from app.arrivals.store import save_arrivals
from app.departures.detector import Departure, DepartureDetector
from app.departures.store import save_departures

CSV_FIELDS = [
    "service_date",
    "trip_id",
    "route_id",
    "stop_id",
    "stop_sequence",
    "observed_at",
    "method",
    "vehicle_id",
]


def main(argv: Sequence[str] | None = None, session_factory: Callable[[], Session] | None = None) -> int:
    args = _parser().parse_args(argv)

    snapshots = _snapshots(args.folder)
    updates = _snapshots(args.trip_updates) if args.trip_updates else []
    for folder, found in ((args.folder, snapshots), (args.trip_updates, updates)):
        if folder and not found:
            print(f"error: no snapshots (*.pb.gz) in {folder}", file=sys.stderr)
            return 1

    detector = ArrivalDetector(max_age=timedelta(seconds=args.max_age))
    departure_detector = DepartureDetector(max_age=timedelta(seconds=args.max_age))
    arrivals: list[Arrival] = []
    departures: list[Departure] = []
    unreadable = unreadable_updates = 0
    pending = deque(updates)
    for path in snapshots:
        # the estimates published up to this poll, before its positions
        while pending and pending[0].name <= path.name:
            estimates = _read(read_trip_updates, pending.popleft())
            if estimates is None:
                unreadable_updates += 1
            else:
                detector.add_estimates(estimates)

        snapshot = _read(read_snapshot, path)
        if snapshot is None:
            unreadable += 1
        else:
            arrivals += detector.process(*snapshot)
            departures += departure_detector.process(*snapshot)

    if args.csv:
        _write_csv(args.csv, arrivals)
    saved = _save(session_factory, arrivals, departures) if args.save else None

    by_method = Counter(arrival.method.value for arrival in arrivals)
    print(f"{len(snapshots)} snapshots ({unreadable} unreadable), {len(arrivals)} arrivals")
    if updates:
        print(f"{len(updates)} trip update snapshots ({unreadable_updates} unreadable)")
    for method, count in sorted(by_method.items()):
        print(f"  {method}: {count}")
    if args.csv:
        print(f"written to {args.csv}")
    if saved is not None:
        new_in_db, new_departures = saved
        print(f"{new_in_db} new in the database ({len(arrivals) - new_in_db} already stored)")
        print(f"{new_departures} departures from the first stop of a trip, new in the database")
    return 0


def _snapshots(folder: Path) -> list[Path]:
    """The snapshot files in a folder and its subfolders, in time order."""
    return sorted(folder.rglob("*.pb.gz"), key=lambda path: path.name)


def _read[T](reader: Callable[[Path], T], path: Path) -> T | None:
    """Read one snapshot; a damaged file is reported and gives None."""
    try:
        return reader(path)
    except (OSError, EOFError, DecodeError) as error:
        print(f"warning: skipping {path.name}: {error}", file=sys.stderr)
        return None


def _save(
    session_factory: Callable[[], Session] | None, arrivals: list[Arrival], departures: list[Departure]
) -> tuple[int, int]:
    """Store both in one transaction; returns how many of each were new."""
    if session_factory is None:
        from app.db import SessionLocal

        session_factory = SessionLocal

    session = session_factory()
    try:
        new = save_arrivals(session, arrivals), save_departures(session, departures)
        session.commit()
        return new
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _write_csv(path: Path, arrivals: list[Arrival]) -> None:
    with open(path, "w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for arrival in arrivals:
            writer.writerow(
                {
                    "service_date": arrival.service_date.isoformat(),
                    "trip_id": arrival.trip_id,
                    "route_id": arrival.route_id,
                    "stop_id": arrival.stop_id,
                    "stop_sequence": arrival.stop_sequence,
                    "observed_at": arrival.observed_at.isoformat(),
                    "method": arrival.method.value,
                    "vehicle_id": arrival.vehicle_id,
                }
            )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.arrivals",
        description="Detect arrivals in archived Vehicle Positions and Trip Updates snapshots.",
    )
    parser.add_argument("folder", type=Path, help="collector archive folder (all subfolders are read)")
    parser.add_argument(
        "--trip-updates",
        type=Path,
        metavar="FOLDER",
        help="Trip Updates archive folder for the same period: fills the stops skipped between two positions",
    )
    parser.add_argument("--csv", type=Path, help="write the arrivals to this CSV file")
    parser.add_argument(
        "--save",
        action="store_true",
        help="store the arrivals, and the departures from the first stop, in the database (those already stored are kept)",
    )
    parser.add_argument(
        "--max-age",
        type=int,
        default=120,
        metavar="SECONDS",
        help="ignore positions older than this (default: 120)",
    )
    return parser
