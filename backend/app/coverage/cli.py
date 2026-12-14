"""Store when the collector worked, from its logs (US-09).

    python -m app.coverage <folder>

<folder> is the collector's polls/ folder, with the logs of ALL days: the
stored periods are replaced by the ones found there. Safe to run on a schedule.
Exit code 0 = success, 1 = no successful poll in the folder (nothing changed).
"""

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.coverage.calculator import Period, collection_periods, gaps, successful_polls
from app.models import CollectionPeriod


def main(argv: Sequence[str] | None = None, session_factory: Callable[[], Session] | None = None) -> int:
    args = _parser().parse_args(argv)

    polls = successful_polls(args.folder)
    if not polls:
        print(f"error: no successful polls (*.jsonl) in {args.folder}", file=sys.stderr)
        return 1

    periods = collection_periods(polls)
    _replace(session_factory, periods)

    listed = len(gaps(periods))
    print(f"{len(polls)} successful polls from {polls[0]:%Y-%m-%d %H:%M} to {polls[-1]:%Y-%m-%d %H:%M} UTC")
    print(f"{listed} {'gap' if listed == 1 else 'gaps'} longer than 5 minutes")
    return 0


def _replace(session_factory: Callable[[], Session] | None, periods: list[Period]) -> None:
    """Replace the stored periods, in one transaction."""
    if session_factory is None:
        from app.db import SessionLocal

        session_factory = SessionLocal

    session = session_factory()
    try:
        session.execute(delete(CollectionPeriod))
        session.add_all(CollectionPeriod(started_at=p.started_at, ended_at=p.ended_at) for p in periods)
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.coverage", description="Store when the collector worked, from its logs."
    )
    parser.add_argument("folder", type=Path, help="the collector's polls/ folder, with the logs of all days")
    return parser
