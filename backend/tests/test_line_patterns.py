"""Line delay patterns (GET /api/lines/{route_id}/patterns), US-07.

Service days are fixed dates so that the day of the week and the UTC offset
(winter +2, summer +3) are known: 2026-12-07 is a Monday.
"""

from datetime import date, datetime, time, timedelta

import pytest
from sqlalchemy.orm import Session

from tests.factories import BUCHAREST, TRAM, Schedule

MONDAY = date(2026, 12, 7)
WEEK = {"date_from": "2026-12-07", "date_to": "2026-12-13"}


def get_patterns(client, route_id: str = "R41", **params) -> dict:
    response = client.get(f"/api/lines/{route_id}/patterns", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def hour(body: dict, value: int) -> dict:
    return body["hours"][value]


@pytest.fixture
def schedule(db_session: Session) -> Schedule:
    return Schedule(db_session, "6.41.1")


@pytest.fixture
def line_41(schedule: Schedule):
    """Tram 41 with one trip per direction."""
    route = schedule.route("41", TRAM, color="BE1622")
    return schedule.trip(route, 0, "Piata Presei Libere"), schedule.trip(route, 1, "Ghencea")


def arrive(schedule: Schedule, trip, delay: int | None, day: date, at: time):
    return schedule.arrival(trip, delay, day, scheduled_time=at)


# --- line and buckets ---


def test_line_and_range_are_described(client, schedule, line_41):
    to_presei, _ = line_41
    arrive(schedule, to_presei, 60, MONDAY, time(7, 10))

    body = get_patterns(client, **WEEK)

    assert (body["route_id"], body["short_name"], body["vehicle_type"], body["color"]) == (
        "R41",
        "41",
        "tram",
        "BE1622",
    )
    assert (body["date_from"], body["date_to"]) == ("2026-12-07", "2026-12-13")
    assert body["message"] is None


def test_every_hour_and_weekday_is_listed_even_without_data(client, line_41):
    body = get_patterns(client, **WEEK)

    assert [h["hour"] for h in body["hours"]] == list(range(24))
    assert [d["weekday"] for d in body["weekdays"]] == [1, 2, 3, 4, 5, 6, 7]
    assert all(h["observation_count"] == 0 and h["mean_delay_seconds"] is None for h in body["hours"])
    assert all(d["observation_count"] == 0 and d["mean_delay_seconds"] is None for d in body["weekdays"])


# --- by hour ---


def test_mean_delay_per_hour_covers_both_directions(client, schedule, line_41):
    to_presei, to_ghencea = line_41
    arrive(schedule, to_presei, 60, MONDAY, time(7, 10))
    arrive(schedule, to_presei, 120, MONDAY, time(7, 59))
    arrive(schedule, to_ghencea, 30, MONDAY, time(7, 0))
    arrive(schedule, to_ghencea, 300, MONDAY, time(17, 0))

    body = get_patterns(client, **WEEK)

    assert hour(body, 7) == {"hour": 7, "observation_count": 3, "mean_delay_seconds": pytest.approx(70.0)}
    assert hour(body, 17)["mean_delay_seconds"] == pytest.approx(300.0)
    assert hour(body, 8) == {"hour": 8, "observation_count": 0, "mean_delay_seconds": None}


@pytest.mark.parametrize("day", [MONDAY, date(2026, 7, 6)], ids=["winter", "summer"])
def test_hour_is_in_bucharest_time(client, schedule, line_41, day):
    to_presei, _ = line_41
    arrive(schedule, to_presei, 60, day, time(7, 30))  # 05:30 UTC in winter, 04:30 UTC in summer

    body = get_patterns(client, date_from=day.isoformat(), date_to=day.isoformat())

    assert [h["hour"] for h in body["hours"] if h["observation_count"]] == [7]


def test_hour_is_the_scheduled_not_the_observed_one(client, schedule, line_41):
    to_presei, _ = line_41
    arrive(schedule, to_presei, 300, MONDAY, time(7, 58))  # came at 08:03

    body = get_patterns(client, **WEEK)

    assert hour(body, 7)["observation_count"] == 1
    assert hour(body, 8)["observation_count"] == 0


# --- by day of the week ---


def test_mean_delay_per_weekday(client, schedule, line_41):
    to_presei, to_ghencea = line_41
    arrive(schedule, to_presei, 60, MONDAY, time(8, 0))
    arrive(schedule, to_presei, 120, MONDAY + timedelta(days=1), time(8, 0))
    arrive(schedule, to_ghencea, 180, MONDAY + timedelta(days=1), time(9, 0))
    arrive(schedule, to_presei, 30, MONDAY + timedelta(days=6), time(8, 0))

    weekdays = get_patterns(client, **WEEK)["weekdays"]

    assert weekdays[0] == {"weekday": 1, "observation_count": 1, "mean_delay_seconds": pytest.approx(60.0)}
    assert weekdays[1] == {"weekday": 2, "observation_count": 2, "mean_delay_seconds": pytest.approx(150.0)}
    assert weekdays[6] == {"weekday": 7, "observation_count": 1, "mean_delay_seconds": pytest.approx(30.0)}
    assert [d["observation_count"] for d in weekdays[2:6]] == [0, 0, 0, 0]


def test_weekday_comes_from_the_service_day(client, db_session, schedule, line_41):
    """A trip of Friday's service scheduled at 00:30 on Saturday counts as Friday, hour 0."""
    to_presei, _ = line_41
    friday = MONDAY + timedelta(days=4)
    arrival = arrive(schedule, to_presei, 60, friday, time(0, 30))
    arrival.scheduled_at = datetime.combine(friday + timedelta(days=1), time(0, 30), BUCHAREST)
    db_session.flush()

    body = get_patterns(client, **WEEK)

    assert [d["weekday"] for d in body["weekdays"] if d["observation_count"]] == [5]
    assert hour(body, 0)["observation_count"] == 1


# --- peak hour ---


def test_peak_hour_has_the_highest_mean_delay(client, schedule, line_41):
    to_presei, _ = line_41
    for at, delay in [(time(7, 0), 60), (time(7, 30), 80), (time(17, 0), 300), (time(22, 0), 10)]:
        arrive(schedule, to_presei, delay, MONDAY, at)

    assert get_patterns(client, **WEEK)["peak_hour"] == 17


def test_earliest_hour_wins_a_tie(client, schedule, line_41):
    to_presei, _ = line_41
    arrive(schedule, to_presei, 100, MONDAY, time(18, 0))
    arrive(schedule, to_presei, 100, MONDAY, time(8, 0))

    assert get_patterns(client, **WEEK)["peak_hour"] == 8


def test_peak_hour_when_every_vehicle_is_early(client, schedule, line_41):
    to_presei, _ = line_41
    arrive(schedule, to_presei, -60, MONDAY, time(6, 0))
    arrive(schedule, to_presei, -30, MONDAY, time(9, 0))

    assert get_patterns(client, **WEEK)["peak_hour"] == 9


def test_no_data_gives_no_peak_hour_and_a_message(client, schedule, line_41):
    to_presei, _ = line_41
    arrive(schedule, to_presei, 60, MONDAY - timedelta(days=1), time(8, 0))  # before the range

    body = get_patterns(client, **WEEK)

    assert body["peak_hour"] is None
    assert body["message"] == "Nu există date pentru intervalul selectat."


# --- what is counted ---


def test_range_filters_by_service_date(client, schedule, line_41):
    to_presei, _ = line_41
    arrive(schedule, to_presei, 60, MONDAY, time(8, 0))
    arrive(schedule, to_presei, 999, MONDAY + timedelta(days=7), time(8, 0))

    assert hour(get_patterns(client, **WEEK), 8) == {
        "hour": 8,
        "observation_count": 1,
        "mean_delay_seconds": pytest.approx(60.0),
    }


def test_other_lines_and_arrivals_without_a_delay_are_not_counted(client, schedule, line_41):
    to_presei, _ = line_41
    other = schedule.trip(schedule.route("410"), 0, "Bucur Obor")
    arrive(schedule, to_presei, 60, MONDAY, time(8, 0))
    arrive(schedule, to_presei, None, MONDAY, time(8, 10))
    arrive(schedule, other, 999, MONDAY, time(8, 0))

    assert hour(get_patterns(client, **WEEK), 8)["observation_count"] == 1


def test_default_range_is_the_last_7_days(client, line_41):
    body = get_patterns(client)
    today = datetime.now(BUCHAREST).date()

    assert (body["date_from"], body["date_to"]) == ((today - timedelta(days=6)).isoformat(), today.isoformat())


def test_date_from_after_date_to_is_rejected(client, line_41):
    response = client.get("/api/lines/R41/patterns", params={"date_from": "2026-12-13", "date_to": "2026-12-07"})

    assert response.status_code == 422


def test_unknown_line_is_not_found(client, line_41):
    assert client.get("/api/lines/NOPE/patterns").status_code == 404
