"""US-09: GET /api/coverage, when the data was collected (issue #11).

  AC1  The share of each day in which the collection worked.
  AC2  Gaps longer than 5 minutes, with their start and end.
"""

from datetime import UTC, datetime, timedelta

from app.models import CollectionPeriod
from app.transit import today

# Bucharest midnight at the start of 24 November 2026 (UTC+2)
MIDNIGHT = datetime(2026, 11, 23, 22, 0, 0, tzinfo=UTC)


def hour(hours: float) -> datetime:
    """Hours since midnight of 24 November in Bucharest."""
    return MIDNIGHT + timedelta(hours=hours)


def add_periods(session, *periods: tuple[datetime, datetime]) -> None:
    session.add_all(CollectionPeriod(started_at=start, ended_at=end) for start, end in periods)
    session.flush()


def get(client, date_from: str = "2026-11-24", date_to: str = "2026-11-24") -> dict:
    response = client.get("/api/coverage", params={"date_from": date_from, "date_to": date_to})
    assert response.status_code == 200
    return response.json()


def test_the_share_of_each_day(client, db_session):
    add_periods(db_session, (hour(-30), hour(6)), (hour(12), hour(60)))

    body = get(client, "2026-11-23", "2026-11-25")

    assert (body["date_from"], body["date_to"]) == ("2026-11-23", "2026-11-25")
    assert body["days"] == [
        {"day": "2026-11-23", "uptime_pct": 100.0},
        {"day": "2026-11-24", "uptime_pct": 75.0},
        {"day": "2026-11-25", "uptime_pct": 100.0},
    ]
    assert body["message"] is None


def test_gaps_have_a_start_an_end_and_a_duration(client, db_session):
    add_periods(db_session, (hour(-5), hour(6)), (hour(6.25), hour(30)))

    gaps = get(client)["gaps"]

    # Bucharest time, like every time in the app (NFR-03)
    assert gaps == [
        {"started_at": "2026-11-24T06:00:00+02:00", "ended_at": "2026-11-24T06:15:00+02:00", "duration_seconds": 900}
    ]


def test_gaps_up_to_5_minutes_are_not_listed(client, db_session):
    add_periods(db_session, (hour(-5), hour(6)), (hour(6) + timedelta(minutes=5), hour(30)))

    assert get(client)["gaps"] == []


def test_only_gaps_of_the_requested_days_are_listed(client, db_session):
    add_periods(
        db_session,
        (hour(-48), hour(-20)),
        (hour(-19), hour(-1)),  # gap on the 23rd
        (hour(2), hour(10)),  # gap over midnight, 23rd to 24th
        (hour(11), hour(30)),  # gap on the 24th
        (hour(31), hour(60)),  # gap on the 25th
    )

    starts = [gap["started_at"] for gap in get(client)["gaps"]]

    assert starts == ["2026-11-23T23:00:00+02:00", "2026-11-24T10:00:00+02:00"]


def test_the_first_and_last_moment_of_the_collection(client, db_session):
    add_periods(db_session, (hour(1), hour(6)), (hour(12), hour(30)))

    body = get(client)

    # of the whole collection, not only of the requested days
    assert body["collected_from"] == "2026-11-24T01:00:00+02:00"
    assert body["collected_until"] == "2026-11-25T06:00:00+02:00"


def test_the_hour_repeated_when_the_clock_changes_is_counted(client, db_session):
    # 25 October 2026 has 25 hours: at 04:00 (UTC+3) the clock goes back to 03:00 (UTC+2)
    start = datetime(2026, 10, 24, 21, 0, tzinfo=UTC)
    add_periods(
        db_session,
        (start - timedelta(hours=2), start),
        (start + timedelta(hours=2), start + timedelta(hours=10)),  # 02:00 to 09:00: 8 hours
        (start + timedelta(hours=13), start + timedelta(hours=30)),  # from 12:00
    )

    body = get(client, "2026-10-25", "2026-10-25")

    assert body["days"] == [{"day": "2026-10-25", "uptime_pct": 80.0}]
    assert [(gap["started_at"], gap["ended_at"]) for gap in body["gaps"]] == [
        ("2026-10-25T00:00:00+03:00", "2026-10-25T02:00:00+03:00"),
        ("2026-10-25T09:00:00+02:00", "2026-10-25T12:00:00+02:00"),
    ]


def test_days_outside_the_collection_are_unknown(client, db_session):
    add_periods(db_session, (hour(0), hour(24)))

    body = get(client, "2026-11-23", "2026-11-25")

    assert [day["uptime_pct"] for day in body["days"]] == [None, 100.0, None]
    assert body["message"] is None


def test_without_data_there_is_a_message(client):
    body = get(client)

    assert body["days"] == [{"day": "2026-11-24", "uptime_pct": None}]
    assert body["gaps"] == []
    assert (body["collected_from"], body["collected_until"]) == (None, None)
    assert body["message"]


def test_the_last_7_days_by_default(client):
    body = client.get("/api/coverage").json()

    assert body["date_to"] == today().isoformat()
    assert len(body["days"]) == 7


def test_a_reversed_range_is_refused(client):
    response = client.get("/api/coverage", params={"date_from": "2026-11-25", "date_to": "2026-11-24"})

    assert response.status_code == 422
