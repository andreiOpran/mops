"""The statistics stay fast with months of data (NFR-04).

- They are computed from indexes alone: reading the arrivals from the table
  itself takes ~15 s for a busy line on the server's disk.
- The browser keeps them for a few minutes, so going back to a page is instant.
- The rankings read the whole network, so the server keeps them until the next
  day is processed.
"""

import re
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import event, text
from sqlalchemy.orm import Session

from app.models import ProcessedDay
from tests.factories import BUCHAREST, BUS, TRAM, Schedule


def today() -> date:
    return datetime.now(BUCHAREST).date()


@pytest.fixture
def schedule(db_session: Session) -> Schedule:
    return Schedule(db_session, "6.41.1")


@pytest.fixture
def trips(schedule: Schedule):
    """Tram 41 and bus 410 at Piata Unirii (stop A), with one arrival each."""
    ghencea = schedule.stop("C", "Ghencea", "Bd. Ghencea, Bucuresti", lat=44.480)
    unirii = schedule.stop("A", "Piata Unirii", "Bd. Regina Maria, Bucuresti", lat=44.430)
    tram = schedule.trip(schedule.route("41", TRAM), 0, "Piata Unirii", [ghencea, unirii])
    bus = schedule.trip(schedule.route("410", BUS), 0, "Piata Unirii", [ghencea, unirii])
    schedule.arrival(tram, 300, today(), stop_id="A")
    schedule.arrival(bus, 60, today(), stop_id="A")
    return tram, bus


STATISTICS = [
    "/api/lines/R41/stats",
    "/api/lines/R41/patterns",
    "/api/lines/R41/distribution",
    "/api/stops/A/stats",
    "/api/stops/A/stats?time_from=07:00&time_to=09:00",
    "/api/stations/A/stats",
    "/api/stations/A/stats?time_from=07:00&time_to=09:00",
    "/api/rankings?min_observations=1",
]


# --- indexes ---


@pytest.fixture
def other_arrivals(db_session: Session, trips) -> None:
    """10,000 arrivals of other lines, stops and days: with a handful of rows
    any index is as good as another."""
    db_session.execute(
        text("""
            INSERT INTO arrivals (service_date, trip_id, route_id, stop_id, stop_sequence,
                                  observed_at, method, scheduled_at, delay_seconds)
            SELECT :today - n % 50, 'other' || n, 'R' || n % 97, 'S' || n % 89, 1, now(), 'stopped_at', now(), 60
            FROM generate_series(1, 10000) AS n
        """),
        {"today": today()},
    )
    db_session.execute(text("ANALYZE arrivals"))
    # As after the daily VACUUM, which can't run inside the test's transaction.
    db_session.execute(text("UPDATE pg_class SET relallvisible = relpages WHERE relname = 'arrivals'"))


@pytest.mark.parametrize("url", STATISTICS)
def test_statistics_are_read_from_an_index_alone(client, db_session, other_arrivals, url):
    connection = db_session.connection()
    queries = []

    def record(conn, cursor, statement, parameters, context, executemany):
        if re.search(r"\bFROM arrivals\b", statement):
            queries.append((statement, parameters))

    event.listen(connection, "before_cursor_execute", record)
    try:
        assert client.get(url).status_code == 200
    finally:
        event.remove(connection, "before_cursor_execute", record)

    # The table is still small enough to be read whole.
    db_session.execute(text("SET LOCAL enable_seqscan = off"))
    db_session.execute(text("SET LOCAL enable_bitmapscan = off"))
    assert queries
    for statement, parameters in queries:
        plan = "\n".join(row[0] for row in connection.exec_driver_sql("EXPLAIN " + statement, parameters))
        assert re.search(r"Index Only Scan using \w+ on arrivals", plan), plan


# --- kept by the browser ---


@pytest.mark.parametrize("url", [*STATISTICS, "/api/coverage"])
def test_the_browser_keeps_statistics_for_a_few_minutes(client, trips, url):
    assert client.get(url).headers["cache-control"] == "public, max-age=300"


def test_errors_are_not_kept(client, trips):
    response = client.get("/api/lines/unknown/stats")

    assert response.status_code == 404
    assert "cache-control" not in response.headers


# --- rankings kept by the server ---


def process(session: Session, day: date, hour: int) -> None:
    """What the daily job does at the end of a day."""
    session.add(ProcessedDay(day=day, processed_at=datetime(2026, 12, 14, hour, tzinfo=UTC)))
    session.flush()


def observations(client, **params) -> int:
    body = client.get("/api/rankings", params={"min_observations": 1, **params}).json()
    return sum(line["observation_count"] for line in body["lines"])


def test_rankings_are_computed_once_for_the_same_data(client, db_session, schedule, trips):
    process(db_session, today() - timedelta(days=1), hour=1)
    assert observations(client) == 2

    # An arrival of a day still being processed: not shown before the day is done.
    schedule.arrival(trips[0], 120, today() - timedelta(days=2), stop_id="A")

    assert observations(client) == 2


def test_rankings_are_computed_again_after_a_day_is_processed(client, db_session, schedule, trips):
    process(db_session, today() - timedelta(days=1), hour=1)
    assert observations(client) == 2

    schedule.arrival(trips[0], 120, today() - timedelta(days=2), stop_id="A")
    process(db_session, today(), hour=2)

    assert observations(client) == 3


def test_rankings_of_other_days_or_another_minimum_are_not_mixed_up(client, db_session, trips):
    process(db_session, today(), hour=1)
    yesterday = str(today() - timedelta(days=1))
    assert observations(client) == 2

    assert observations(client, date_from=yesterday, date_to=yesterday) == 0
    assert observations(client, min_observations=2) == 0
    assert observations(client) == 2


def test_more_rankings_come_from_the_same_computation(client, db_session, schedule, trips):
    """Asking for more must not read the whole network again."""
    process(db_session, today(), hour=1)
    assert observations(client, limit=1) == 1

    schedule.arrival(trips[0], 120, today() - timedelta(days=2), stop_id="A")

    assert observations(client, limit=10) == 2


def test_rankings_are_not_kept_without_processed_days(client, schedule, trips):
    """On a developer's computer the arrivals are added by hand."""
    assert observations(client) == 2

    schedule.arrival(trips[0], 120, today() - timedelta(days=2), stop_id="A")

    assert observations(client) == 3
