"""US-09: python -m app.coverage <folder> stores when the collector worked (issue #11).

<folder> is the collector's polls/ folder, with the logs of every day.
"""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select

from app.coverage.cli import main
from app.models import CollectionPeriod

T0 = datetime(2026, 11, 24, 8, 0, 0, tzinfo=UTC)


def at(seconds: int) -> datetime:
    return T0 + timedelta(seconds=seconds)


def write_polls(folder: Path, times: list[datetime], outcome: str = "saved") -> Path:
    folder.mkdir(exist_ok=True)
    with open(folder / "2026-11-24.jsonl", "a") as log:
        for time in times:
            log.write(json.dumps({"t": time.isoformat(), "feed": "vehiclePositions", "outcome": outcome}) + "\n")
    return folder


def stored(session) -> list[tuple[datetime, datetime]]:
    rows = session.scalars(select(CollectionPeriod).order_by(CollectionPeriod.started_at))
    return [(row.started_at, row.ended_at) for row in rows]


def test_stores_the_periods_of_collection(db_session, tmp_path, capsys):
    polls = write_polls(tmp_path / "polls", [at(0), at(15), at(900), at(915)])

    assert main([str(polls)], session_factory=lambda: db_session) == 0

    assert stored(db_session) == [(at(0), at(15)), (at(900), at(915))]
    out = capsys.readouterr().out
    assert "4 successful polls" in out
    assert "1 gap longer than 5 minutes" in out


def test_running_again_changes_nothing(db_session, tmp_path):
    polls = write_polls(tmp_path / "polls", [at(0), at(15), at(900)])
    main([str(polls)], session_factory=lambda: db_session)
    first = stored(db_session)

    assert main([str(polls)], session_factory=lambda: db_session) == 0

    assert stored(db_session) == first


def test_new_polls_continue_the_last_period(db_session, tmp_path):
    polls = write_polls(tmp_path / "polls", [at(0), at(15)])
    main([str(polls)], session_factory=lambda: db_session)
    write_polls(polls, [at(30), at(45)])

    main([str(polls)], session_factory=lambda: db_session)

    assert stored(db_session) == [(at(0), at(45))]


def test_a_folder_without_successful_polls_fails_and_keeps_the_stored_periods(db_session, tmp_path, capsys):
    main([str(write_polls(tmp_path / "polls", [at(0), at(15)]))], session_factory=lambda: db_session)
    (tmp_path / "empty").mkdir()
    only_errors = write_polls(tmp_path / "errors", [at(0)], outcome="error")

    for folder in (tmp_path / "empty", only_errors):
        assert main([str(folder)], session_factory=lambda: db_session) == 1
        assert str(folder) in capsys.readouterr().err

    assert stored(db_session) == [(at(0), at(15))]
