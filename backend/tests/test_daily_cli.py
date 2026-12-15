"""T-08: python -m app.daily <archive> brings the database up to date.

<archive> is the collector's data folder: static/, raw/vehiclePositions/,
raw/tripUpdates/ and polls/. One run imports the new timetables, processes the
finished days that were not processed yet (arrivals, then delays) and updates
the data coverage. It is safe to run as often as needed.

Uses the timetable from tests/gtfs_fixture.py: trip T112_LV_1 is at stop #0 at
06:00 (first stop: no delay) and at stop #1 at 06:07 = 04:07 UTC.
"""

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import event, func, select

from app.daily.cli import main
from app.db import engine
from app.models import Arrival, CollectionPeriod, Departure, FeedVersion, ProcessedDay
from tests.gtfs_fixture import build_gtfs_zip
from tests.rt_fixture import IN_TRANSIT_TO, STOPPED_AT, write_snapshot, write_trip_updates

MONDAY = date(2026, 11, 16)
TUESDAY = MONDAY + timedelta(days=1)
WEDNESDAY = MONDAY + timedelta(days=2)


def at(day: date, hour: int, minute: int = 0, second: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, second, tzinfo=UTC)


def add_day(archive: Path, day: date) -> None:
    """Trip T112_LV_1, 200 s late at its second stop."""
    positions = archive / "raw" / "vehiclePositions"
    write_snapshot(positions, at(day, 3, 59), [("T112_LV_1", 0, STOPPED_AT)])
    write_snapshot(positions, at(day, 4, 10, 20), [("T112_LV_1", 1, STOPPED_AT)])
    write_trip_updates(archive / "raw" / "tripUpdates", at(day, 3, 59), [("T112_LV_1", 1, at(day, 4, 7))])
    poll = {"t": at(day, 3, 59).isoformat(), "feed": "vehiclePositions", "outcome": "saved"}
    (archive / "polls").mkdir(exist_ok=True)
    (archive / "polls" / f"{day}.jsonl").write_text(json.dumps(poll) + "\n")


@pytest.fixture
def archive(tmp_path: Path) -> Path:
    """The collector's data folder, with one timetable and no days."""
    root = tmp_path / "stb-collector"
    (root / "static").mkdir(parents=True)
    build_gtfs_zip(root / "static" / "20261029T205111Z_abc.zip", version="6.41")
    return root


@pytest.fixture
def run(db_session, archive):
    def run_at(now: datetime, *options: str) -> int:
        code = main([str(archive), *options], session_factory=lambda: db_session, now=now)
        db_session.expire_all()
        return code

    return run_at


def delays(session) -> list[tuple[date, int, int | None]]:
    rows = session.execute(
        select(Arrival.service_date, Arrival.stop_sequence, Arrival.delay_seconds).order_by(
            Arrival.service_date, Arrival.stop_sequence
        )
    )
    return [tuple(row) for row in rows]


def processed(session) -> list[date]:
    return list(session.scalars(select(ProcessedDay.day).order_by(ProcessedDay.day)))


def count(session, model) -> int:
    return session.scalar(select(func.count()).select_from(model))


# --- one finished day ---------------------------------------------------------------


def test_a_finished_day_gets_its_arrivals_delays_and_coverage(db_session, archive, run):
    add_day(archive, MONDAY)

    assert run(at(TUESDAY, 0, 5)) == 0

    assert count(db_session, FeedVersion) == 1
    assert delays(db_session) == [(MONDAY, 0, None), (MONDAY, 1, 200)]
    assert processed(db_session) == [MONDAY]
    assert db_session.scalars(select(CollectionPeriod.started_at)).all() == [at(MONDAY, 3, 59)]


def test_the_current_day_waits_until_it_is_over(db_session, archive, run):
    add_day(archive, MONDAY)

    # the folders of the archive are UTC days
    assert run(at(MONDAY, 23, 59)) == 0
    assert delays(db_session) == []
    assert processed(db_session) == []
    # the coverage does not have to wait
    assert count(db_session, CollectionPeriod) == 1

    assert run(at(TUESDAY, 0, 0)) == 0
    assert processed(db_session) == [MONDAY]


def test_a_processed_day_is_not_read_again(db_session, archive, run, capsys):
    add_day(archive, MONDAY)
    run(at(TUESDAY, 0, 5))
    write_snapshot(archive / "raw" / "vehiclePositions", at(MONDAY, 5), [("T41_LV_1", 1, STOPPED_AT)])
    capsys.readouterr()

    assert run(at(TUESDAY, 1, 5)) == 0

    assert len(delays(db_session)) == 2
    assert "no new day to process" in capsys.readouterr().out


def test_trip_updates_fill_the_skipped_stops(db_session, archive, run):
    positions = archive / "raw" / "vehiclePositions"
    add_day(archive, MONDAY)
    write_snapshot(positions, at(MONDAY, 22, 0), [("T41_LV_1", 0, IN_TRANSIT_TO)])
    write_snapshot(positions, at(MONDAY, 22, 1), [("T41_LV_1", 2, IN_TRANSIT_TO)])
    write_trip_updates(archive / "raw" / "tripUpdates", at(MONDAY, 22, 0), [("T41_LV_1", 1, at(MONDAY, 22, 0, 30))])

    run(at(TUESDAY, 0, 5))

    methods = db_session.execute(
        select(Arrival.stop_sequence, Arrival.method)
        .where(Arrival.trip_id == "T41_LV_1")
        .order_by(Arrival.stop_sequence)
    )
    assert [tuple(row) for row in methods] == [(0, "sequence_advance"), (1, "trip_update_estimate")]


def test_a_day_without_trip_updates_is_processed_from_positions(db_session, archive, run):
    write_snapshot(archive / "raw" / "vehiclePositions", at(MONDAY, 4, 10, 20), [("T112_LV_1", 1, STOPPED_AT)])
    (archive / "polls").mkdir()

    run(at(TUESDAY, 0, 5))

    assert delays(db_session) == [(MONDAY, 1, 200)]
    assert processed(db_session) == [MONDAY]


def test_a_finished_day_gets_its_departures_from_the_terminus(db_session, archive, run, capsys):
    positions = archive / "raw" / "vehiclePositions"
    write_snapshot(positions, at(MONDAY, 4, 1, 15), [("T112_LV_1", 0, STOPPED_AT)])
    write_snapshot(positions, at(MONDAY, 4, 1, 30), [("T112_LV_1", 1, IN_TRANSIT_TO)])
    write_snapshot(positions, at(MONDAY, 4, 7), [("T112_LV_1", 1, STOPPED_AT)])

    assert run(at(TUESDAY, 0, 5)) == 0

    rows = db_session.execute(select(Departure.trip_id, Departure.stop_id, Departure.delay_seconds)).all()
    assert [tuple(row) for row in rows] == [("T112_LV_1", "S1", 90)]  # planned at 06:00 = 04:00 UTC
    # the arrivals are as before: still no delay at the first stop
    assert delays(db_session) == [(MONDAY, 0, None), (MONDAY, 1, 0)]
    assert "1 departures from the first stop" in capsys.readouterr().out


@pytest.fixture
def vacuums():
    """The VACUUM statements sent to the database."""
    sent = []

    def record(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith("VACUUM"):
            sent.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    yield sent
    event.remove(engine, "before_cursor_execute", record)


def test_the_statistics_stay_fast_after_a_day_is_added(archive, run, vacuums):
    """PostgreSQL answers from the indexes alone only for the part of the table
    that was vacuumed, and by itself it would do that about once a week."""
    add_day(archive, MONDAY)
    run(at(TUESDAY, 0, 5))
    assert vacuums == ["VACUUM (ANALYZE) arrivals"]

    run(at(TUESDAY, 1, 5))  # no new day
    assert len(vacuums) == 1


# --- missed days --------------------------------------------------------------------


def test_missed_days_are_caught_up(db_session, archive, run):
    add_day(archive, MONDAY)
    add_day(archive, TUESDAY)

    assert run(at(WEDNESDAY, 0, 5)) == 0

    assert delays(db_session) == [(MONDAY, 0, None), (MONDAY, 1, 200), (TUESDAY, 0, None), (TUESDAY, 1, 200)]
    assert processed(db_session) == [MONDAY, TUESDAY]


def test_days_older_than_the_limit_are_left_alone(db_session, archive, run):
    """The first run on the server must not start on weeks of data."""
    add_day(archive, MONDAY)
    add_day(archive, TUESDAY)

    run(at(WEDNESDAY, 0, 5), "--days", "1")
    assert processed(db_session) == [TUESDAY]

    run(at(WEDNESDAY, 0, 5), "--days", "2")
    assert processed(db_session) == [MONDAY, TUESDAY]


def test_three_days_back_by_default(db_session, archive, run):
    days = [MONDAY + timedelta(days=n) for n in range(5)]
    for day in days:
        add_day(archive, day)

    run(at(days[-1] + timedelta(days=1), 0, 5))

    assert processed(db_session) == days[-3:]


def test_a_day_without_snapshots_is_not_marked_as_processed(db_session, archive, run):
    """The collector was down, or the day was not copied yet."""
    add_day(archive, TUESDAY)

    assert run(at(WEDNESDAY, 0, 5)) == 0

    assert processed(db_session) == [TUESDAY]


# --- problems -----------------------------------------------------------------------


def test_a_broken_timetable_stops_the_run_and_the_next_one_finishes_the_day(db_session, archive, run, capsys):
    """A delay is never changed once computed, so no day may be computed while
    the timetable that applies to it is missing."""
    add_day(archive, MONDAY)
    broken = archive / "static" / "20261115T090000Z_bad.zip"
    broken.write_bytes(b"not a zip file")

    assert run(at(TUESDAY, 0, 5)) == 1
    assert broken.name in capsys.readouterr().err
    assert delays(db_session) == []
    assert processed(db_session) == []

    build_gtfs_zip(broken, version="6.42", bus_112_minutes_later=1)
    assert run(at(TUESDAY, 1, 5)) == 0
    assert delays(db_session) == [(MONDAY, 0, None), (MONDAY, 1, 140)]
    assert processed(db_session) == [MONDAY]


def test_a_day_whose_delays_failed_is_tried_again(db_session, archive, run, monkeypatch):
    add_day(archive, MONDAY)
    with monkeypatch.context() as patch:
        patch.setattr("app.daily.cli.compute_delays", lambda session: 1 / 0)
        assert run(at(TUESDAY, 0, 5)) == 1
    assert processed(db_session) == []

    assert run(at(TUESDAY, 1, 5)) == 0

    assert delays(db_session) == [(MONDAY, 0, None), (MONDAY, 1, 200)]
    assert processed(db_session) == [MONDAY]


def test_a_folder_that_is_not_the_archive_fails(db_session, tmp_path, capsys):
    assert main([str(tmp_path)], session_factory=lambda: db_session, now=at(TUESDAY, 0, 5)) == 1

    assert str(tmp_path) in capsys.readouterr().err
