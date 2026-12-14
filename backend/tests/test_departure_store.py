"""US-17: saving the departures from the terminus, with their delay (issue #32).

  AC2  The delay is compared with the scheduled departure of the first stop, in
       seconds (negative = left early).
  AC4  Reprocessing the same period adds nothing.

Schedule used (tests/gtfs_fixture.py), all on weekdays (service LV):
  T112_LV_1: S1 #0 06:00, S3 #1 06:07
  T41_LV_1:  S3 #0 25:00 (leaves 25:00:30), S1 #1 (no time), S2 #2 25:10
Monday 16.11.2026 is winter time (UTC+2): 06:00 local = 04:00 UTC.
"""

from datetime import UTC, date, datetime
from pathlib import Path

from sqlalchemy import select

from app.departures.detector import Departure
from app.departures.store import save_departures
from app.gtfs.importer import import_feed
from app.models import Departure as DepartureRow
from app.models import FeedVersion
from tests.gtfs_fixture import build_gtfs_zip

MONDAY = date(2026, 11, 16)


def utc(hour: int, minute: int, second: int = 0, day: int = 16) -> datetime:
    return datetime(2026, 11, day, hour, minute, second, tzinfo=UTC)


def timetable(session, folder: Path, retrieved: str, minutes_later: int = 0) -> FeedVersion:
    """Import a timetable as the collector names it: <retrieved>_<hash>.zip."""
    archive = build_gtfs_zip(
        folder / f"{retrieved}_{minutes_later:04d}.zip", version="6.41", bus_112_minutes_later=minutes_later
    )
    return import_feed(session, archive)


def departure(observed_at: datetime, trip: str = "T112_LV_1", seq: int = 0) -> Departure:
    return Departure(
        service_date=MONDAY,
        trip_id=trip,
        route_id="112",
        stop_sequence=seq,
        observed_at=observed_at,
        vehicle_id="V1",
    )


def stored(session) -> list[DepartureRow]:
    session.expire_all()
    return list(session.scalars(select(DepartureRow).order_by(DepartureRow.trip_id)))


def test_saves_every_field(db_session, tmp_path):
    feed = timetable(db_session, tmp_path, "20261029T205111Z")

    assert save_departures(db_session, [departure(utc(4, 1, 30))]) == 1

    [row] = stored(db_session)
    assert (row.service_date, row.trip_id, row.route_id) == (MONDAY, "T112_LV_1", "112")
    assert (row.stop_id, row.stop_sequence) == ("S1", 0)
    assert row.scheduled_at == utc(4, 0)  # 06:00 local
    assert row.observed_at == utc(4, 1, 30)
    assert row.delay_seconds == 90
    assert (row.vehicle_id, row.feed_version_id) == ("V1", feed.id)


def test_leaving_early_is_negative(db_session, tmp_path):
    timetable(db_session, tmp_path, "20261029T205111Z")

    save_departures(db_session, [departure(utc(3, 59, 15))])

    assert stored(db_session)[0].delay_seconds == -45


def test_a_departure_after_midnight_belongs_to_the_service_day(db_session, tmp_path):
    timetable(db_session, tmp_path, "20261029T205111Z")

    # arrival 25:00:00, departure 25:00:30 on Monday = Monday 23:00:30 UTC
    save_departures(db_session, [departure(utc(23, 2, 30), trip="T41_LV_1")])

    [row] = stored(db_session)
    assert row.service_date == MONDAY
    assert row.delay_seconds == 120  # against the departure, not the arrival


def test_only_the_first_stop_of_the_trip_counts(db_session, tmp_path):
    timetable(db_session, tmp_path, "20261029T205111Z")

    assert save_departures(db_session, [departure(utc(4, 8), seq=1)]) == 0
    assert stored(db_session) == []


def test_a_trip_missing_from_the_timetable_is_left_out(db_session, tmp_path):
    timetable(db_session, tmp_path, "20261029T205111Z")

    assert save_departures(db_session, [departure(utc(4, 1), trip="UNKNOWN")]) == 0


def test_without_a_timetable_nothing_is_saved(db_session):
    assert save_departures(db_session, [departure(utc(4, 1))]) == 0


def test_the_timetable_in_force_at_that_moment_is_used(db_session, tmp_path):
    timetable(db_session, tmp_path, "20261029T205111Z")
    timetable(db_session, tmp_path, "20261116T120000Z", minutes_later=10)  # later that day

    save_departures(db_session, [departure(utc(4, 1))])

    assert stored(db_session)[0].delay_seconds == 60


def test_saving_again_adds_nothing_and_changes_nothing(db_session, tmp_path):
    timetable(db_session, tmp_path, "20261029T205111Z")
    save_departures(db_session, [departure(utc(4, 1))])

    assert save_departures(db_session, [departure(utc(4, 9))]) == 0

    assert [row.delay_seconds for row in stored(db_session)] == [60]
