"""CSV export of the arrivals (GET /api/export/arrivals.csv), US-10."""

import csv
import io
from datetime import date, datetime, time, timedelta

import pytest
from sqlalchemy.orm import Session

from app.routers import export
from tests.factories import BUCHAREST, TRAM, Schedule

URL = "/api/export/arrivals.csv"
HEADER = [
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


def today() -> date:
    return datetime.now(BUCHAREST).date()


def get_csv(client, **params) -> list[dict]:
    response = client.get(URL, params=params)
    assert response.status_code == 200, response.text
    return list(csv.DictReader(io.StringIO(response.text)))


@pytest.fixture
def schedule(db_session: Session) -> Schedule:
    return Schedule(db_session, "6.41.1")


@pytest.fixture
def lines(schedule: Schedule):
    """Tram 41 and bus 335, both calling at stop SU1 (Piata Unirii)."""
    schedule.stop("SU1", "Piata Unirii")
    tram = schedule.trip(schedule.route("41", TRAM), 0, "Piata Presei Libere")
    bus = schedule.trip(schedule.route("335"), 1, "Baneasa")
    return tram, bus


# --- file ---


def test_header_has_the_fr05_fields_in_order(client, lines):
    response = client.get(URL)

    assert response.text.splitlines()[0].split(",") == HEADER


def test_is_a_csv_attachment_named_after_the_filters(client, lines):
    response = client.get(URL, params={"route_id": "R41", "date_from": "2026-12-01", "date_to": "2026-12-07"})

    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert response.headers["content-disposition"] == 'attachment; filename="sosiri_R41_2026-12-01_2026-12-07.csv"'


def test_file_name_keeps_only_safe_characters(client, schedule, lines):
    schedule.stop("A/B 1", "Ciudat")

    response = client.get(URL, params={"stop_id": "A/B 1", "date_from": "2026-12-01", "date_to": "2026-12-01"})

    assert 'filename="sosiri_A-B-1_2026-12-01_2026-12-01.csv"' in response.headers["content-disposition"]


def test_lines_end_with_crlf(client, schedule, lines):
    schedule.arrival(lines[0], 60, today(), stop_id="SU1")

    assert client.get(URL).content.count(b"\r\n") == 2


# --- rows ---


def test_row_has_every_field(client, schedule, lines):
    tram, _ = lines
    arrival = schedule.arrival(tram, 75, date(2026, 12, 7), stop_id="SU1", scheduled_time=time(7, 58))
    arrival.vehicle_id = "V123"

    [row] = get_csv(client, date_from="2026-12-07", date_to="2026-12-07")

    assert row == {
        "service_date": "2026-12-07",
        "trip_id": tram.trip_id,
        "route_id": "R41",
        "route_short_name": "41",
        "stop_id": "SU1",
        "stop_name": "Piata Unirii",
        "stop_sequence": "0",
        "scheduled_at": "2026-12-07T07:58:00+02:00",
        "observed_at": "2026-12-07T07:59:15+02:00",
        "delay_seconds": "75",
        "method": "stopped_at",
        "vehicle_id": "V123",
    }


def test_summer_times_have_the_summer_offset(client, schedule, lines):
    schedule.arrival(lines[0], 0, date(2026, 7, 6), scheduled_time=time(7, 58))

    [row] = get_csv(client, date_from="2026-07-06", date_to="2026-07-06")

    assert row["scheduled_at"] == "2026-07-06T07:58:00+03:00"


def test_arrival_without_a_delay_has_empty_fields(client, schedule, lines):
    schedule.arrival(lines[0], None, today())

    [row] = get_csv(client)

    assert (row["scheduled_at"], row["delay_seconds"], row["vehicle_id"]) == ("", "", "")
    assert row["observed_at"] != ""


def test_names_are_empty_when_not_in_any_timetable(client, schedule, lines):
    schedule.arrival(lines[0], 0, today(), stop_id="GONE")

    [row] = get_csv(client)

    assert (row["stop_id"], row["stop_name"]) == ("GONE", "")


def test_names_come_from_the_newest_timetable(client, db_session, schedule, lines):
    schedule.arrival(lines[0], 0, today(), stop_id="SU1")
    Schedule(db_session, "6.42.0").stop("SU1", "Piata Unirii 2")

    assert get_csv(client)[0]["stop_name"] == "Piata Unirii 2"


def test_rows_are_ordered_by_day_trip_and_stop(client, schedule, lines):
    tram, bus = lines
    yesterday = today() - timedelta(days=1)
    schedule.arrival(bus, 0, today())
    schedule.arrival(tram, 0, today())
    schedule.arrival(tram, 0, today())
    schedule.arrival(tram, 0, yesterday)

    rows = [(r["service_date"], r["trip_id"], r["stop_sequence"]) for r in get_csv(client)]

    assert rows == [
        (yesterday.isoformat(), tram.trip_id, "0"),
        (today().isoformat(), tram.trip_id, "0"),
        (today().isoformat(), tram.trip_id, "1"),
        (today().isoformat(), bus.trip_id, "0"),
    ]


# --- filters ---


@pytest.fixture
def mixed(schedule, lines):
    """41 and 335 at SU1 and elsewhere, today and 10 days ago."""
    tram, bus = lines
    for trip in (tram, bus):
        schedule.arrival(trip, 0, today(), stop_id="SU1")
        schedule.arrival(trip, 0, today(), stop_id="OTHER")
        schedule.arrival(trip, 0, today() - timedelta(days=10), stop_id="SU1")


def keys(rows: list[dict]) -> set[tuple[str, str]]:
    return {(r["route_short_name"], r["stop_id"]) for r in rows}


def test_by_line(client, mixed):
    rows = get_csv(client, route_id="R41")

    assert keys(rows) == {("41", "SU1"), ("41", "OTHER")}


def test_by_stop(client, mixed):
    rows = get_csv(client, stop_id="SU1")

    assert keys(rows) == {("41", "SU1"), ("335", "SU1")}


def test_by_line_and_stop(client, mixed):
    rows = get_csv(client, route_id="R41", stop_id="SU1")

    assert len(rows) == 1
    assert keys(rows) == {("41", "SU1")}


def test_default_range_is_the_last_7_days(client, mixed):
    assert {r["service_date"] for r in get_csv(client)} == {today().isoformat()}


def test_by_date_range(client, mixed):
    day = (today() - timedelta(days=10)).isoformat()

    rows = get_csv(client, date_from=day, date_to=day)

    assert len(rows) == 2
    assert {r["service_date"] for r in rows} == {day}


def test_unfiltered_export_is_limited_to_31_days(client, lines):
    params = {"date_from": "2026-11-01"}

    assert client.get(URL, params={**params, "date_to": "2026-12-01"}).status_code == 200
    assert client.get(URL, params={**params, "date_to": "2026-12-02"}).status_code == 422
    assert client.get(URL, params={**params, "date_to": "2026-12-02", "route_id": "R41"}).status_code == 200


def test_range_longer_than_366_days_is_rejected(client, lines):
    response = client.get(URL, params={"route_id": "R41", "date_from": "2026-01-01", "date_to": "2027-01-02"})

    assert response.status_code == 422


def test_unknown_line_or_stop_is_not_found(client, lines):
    assert client.get(URL, params={"route_id": "NOPE"}).status_code == 404
    assert client.get(URL, params={"stop_id": "NOPE"}).status_code == 404


# --- streaming ---


def test_export_bigger_than_one_chunk_is_complete(client, schedule, lines, monkeypatch):
    """Batches of 2 rows from the cursor, chunks of 3 rows: 10 rows must all arrive once."""
    monkeypatch.setattr(export, "FETCH_ROWS", 2)
    monkeypatch.setattr(export, "CHUNK_ROWS", 3)
    tram, _ = lines
    for delay in range(10):
        schedule.arrival(tram, delay, today())

    rows = get_csv(client)

    assert [r["delay_seconds"] for r in rows] == [str(d) for d in range(10)]


def test_response_is_streamed_in_chunks(client, schedule, lines, monkeypatch):
    monkeypatch.setattr(export, "CHUNK_ROWS", 3)
    tram, _ = lines
    for delay in range(10):
        schedule.arrival(tram, delay, today())

    with client.stream("GET", URL) as response:
        chunks = [chunk for chunk in response.iter_bytes() if chunk]

    assert len(chunks) >= 4  # 3 + 3 + 3 + 1 rows (the header rides with the first)
