"""Stop statistics (GET /api/stops/{stop_id}/stats), US-06.

Expected values are computed by hand; percentiles use linear interpolation
(PostgreSQL percentile_cont): rank = p * (n - 1).
"""

from datetime import date, datetime, time, timedelta

import pytest
from sqlalchemy.orm import Session

from tests.factories import BUCHAREST, BUS, METRO, TRAM, Schedule

STOP = "SU1"


def today() -> date:
    return datetime.now(BUCHAREST).date()


def get_stats(client, stop_id: str = STOP, **params) -> dict:
    response = client.get(f"/api/stops/{stop_id}/stats", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def line(body: dict, short_name: str) -> dict:
    return next(entry for entry in body["lines"] if entry["short_name"] == short_name)


@pytest.fixture
def schedule(db_session: Session) -> Schedule:
    return Schedule(db_session, "6.41.1")


@pytest.fixture
def stop(schedule: Schedule):
    return schedule.stop(STOP, "Piata Unirii", "Bd. Corneliu Coposu")


@pytest.fixture
def lines(schedule: Schedule, stop):
    """Tram 41 and buses 335 and 100 call at the stop; only 41 and 335 have arrivals."""
    tram_41 = schedule.trip(schedule.route("41", TRAM, color="BE1622"), 0, "Piata Presei Libere", [stop])
    bus_335 = schedule.trip(schedule.route("335", BUS), 1, "Baneasa", [stop])
    schedule.trip(schedule.route("100", BUS), 0, "Aeroport", [stop])
    return tram_41, bus_335


@pytest.fixture
def observed(schedule: Schedule, lines):
    """41: [-120, 0, 60, 90, 300] s; 335: [30, 150, 210] s, all today at the stop."""
    tram_41, bus_335 = lines
    for delay in (-120, 0, 60, 90, 300):
        schedule.arrival(tram_41, delay, today(), stop_id=STOP)
    for delay in (30, 150, 210):
        schedule.arrival(bus_335, delay, today(), stop_id=STOP)


# --- stop and lines ---


def test_stop_is_described(client, observed):
    body = get_stats(client)

    assert body["stop_id"] == STOP
    assert body["name"] == "Piata Unirii"
    assert body["description"] == "Bd. Corneliu Coposu"
    assert body["message"] is None


def test_every_serving_line_is_listed_observed_ones_first(client, observed):
    body = get_stats(client)

    assert [(entry["short_name"], entry["observation_count"]) for entry in body["lines"]] == [
        ("41", 5),
        ("335", 3),
        ("100", 0),
    ]


def test_line_is_described(client, observed):
    tram = line(get_stats(client), "41")

    assert tram["route_id"] == "R41"
    assert tram["vehicle_type"] == "tram"
    assert tram["color"] == "BE1622"
    assert tram["headsign"] == "Piata Presei Libere"


def test_statistics_of_each_line(client, observed):
    body = get_stats(client)
    tram, bus = line(body, "41"), line(body, "335")

    assert tram["mean_delay_seconds"] == pytest.approx(66.0, abs=0.1)  # 330 / 5
    assert tram["median_delay_seconds"] == pytest.approx(60.0, abs=0.1)
    assert tram["p90_delay_seconds"] == pytest.approx(216.0, abs=0.1)  # 90 + 0.6 * (300 - 90)
    assert tram["on_time_pct"] == pytest.approx(60.0, abs=0.1)  # 0, 60, 90
    assert bus["mean_delay_seconds"] == pytest.approx(130.0, abs=0.1)
    assert bus["median_delay_seconds"] == pytest.approx(150.0, abs=0.1)
    assert bus["p90_delay_seconds"] == pytest.approx(198.0, abs=0.1)  # 150 + 0.8 * (210 - 150)
    assert bus["on_time_pct"] == pytest.approx(66.7, abs=0.1)  # 30, 150


def test_total_covers_all_lines(client, observed):
    total = get_stats(client)["total"]

    # [-120, 0, 30, 60, 90, 150, 210, 300]
    assert total["observation_count"] == 8
    assert total["mean_delay_seconds"] == pytest.approx(90.0, abs=0.1)  # 720 / 8
    assert total["median_delay_seconds"] == pytest.approx(75.0, abs=0.1)  # (60 + 90) / 2
    assert total["p90_delay_seconds"] == pytest.approx(237.0, abs=0.1)  # 210 + 0.3 * (300 - 210)
    assert total["on_time_pct"] == pytest.approx(62.5, abs=0.1)  # 0, 30, 60, 90, 150


def test_serving_line_without_arrivals_has_no_statistics(client, observed):
    bus = line(get_stats(client), "100")

    assert bus["headsign"] == "Aeroport"
    assert bus["mean_delay_seconds"] is None
    assert bus["median_delay_seconds"] is None
    assert bus["p90_delay_seconds"] is None
    assert bus["on_time_pct"] is None


def test_metro_lines_are_not_listed(client, schedule, stop, observed):
    schedule.trip(schedule.route("M2", METRO), 0, "Pipera", [stop])

    assert "M2" not in [entry["short_name"] for entry in get_stats(client)["lines"]]


def test_line_observed_here_but_not_in_the_timetable_is_listed(client, schedule, observed):
    elsewhere = schedule.trip(schedule.route("N101"), 0, "Piata Unirii")
    schedule.arrival(elsewhere, 45, today(), stop_id=STOP)

    night = line(get_stats(client), "N101")

    assert night["observation_count"] == 1
    assert night["headsign"] == "Piata Unirii"


def test_arrivals_at_other_stops_are_not_counted(client, schedule, lines, observed):
    tram_41, _ = lines
    schedule.arrival(tram_41, 999, today(), stop_id="OTHER")

    body = get_stats(client)

    assert body["total"]["observation_count"] == 8
    assert line(body, "41")["observation_count"] == 5


def test_arrivals_without_a_calculated_delay_are_not_counted(client, schedule, lines):
    tram_41, _ = lines
    schedule.arrival(tram_41, 60, today(), stop_id=STOP)
    schedule.arrival(tram_41, None, today(), stop_id=STOP)

    body = get_stats(client)

    assert body["total"]["observation_count"] == 1
    assert line(body, "41")["observation_count"] == 1


# --- date range ---


def test_default_range_is_the_last_7_days(client, stop):
    body = get_stats(client)

    assert body["date_from"] == (today() - timedelta(days=6)).isoformat()
    assert body["date_to"] == today().isoformat()


def test_chosen_range_filters_by_service_date(client, schedule, lines):
    tram_41, _ = lines
    for days_ago, delay in [(0, 1), (10, 20), (11, 30), (12, 40)]:
        schedule.arrival(tram_41, delay, today() - timedelta(days=days_ago), stop_id=STOP)

    body = get_stats(
        client,
        date_from=(today() - timedelta(days=11)).isoformat(),
        date_to=(today() - timedelta(days=10)).isoformat(),
    )

    assert body["total"]["observation_count"] == 2
    assert body["total"]["mean_delay_seconds"] == pytest.approx(25.0)


def test_date_from_after_date_to_is_rejected(client, stop):
    response = client.get(
        f"/api/stops/{STOP}/stats",
        params={"date_from": today().isoformat(), "date_to": (today() - timedelta(days=1)).isoformat()},
    )

    assert response.status_code == 422


# --- time window ---


def test_all_day_when_no_time_window(client, observed):
    body = get_stats(client)

    assert (body["time_from"], body["time_to"]) == (None, None)


def test_time_window_includes_its_start_but_not_its_end(client, schedule, lines):
    tram_41, _ = lines
    for scheduled, delay in [(time(6, 59), 1), (time(7, 0), 10), (time(8, 59), 20), (time(9, 0), 2)]:
        schedule.arrival(tram_41, delay, today(), stop_id=STOP, scheduled_time=scheduled)

    body = get_stats(client, time_from="07:00", time_to="09:00")

    assert (body["time_from"], body["time_to"]) == ("07:00:00", "09:00:00")
    assert body["total"]["observation_count"] == 2
    assert body["total"]["mean_delay_seconds"] == pytest.approx(15.0)
    assert line(body, "41")["observation_count"] == 2


def test_time_window_applies_to_every_line(client, schedule, lines):
    tram_41, bus_335 = lines
    schedule.arrival(tram_41, 10, today(), stop_id=STOP, scheduled_time=time(7, 30))
    schedule.arrival(bus_335, 20, today(), stop_id=STOP, scheduled_time=time(18, 0))

    body = get_stats(client, time_from="07:00", time_to="09:00")

    assert [(entry["short_name"], entry["observation_count"]) for entry in body["lines"]] == [
        ("41", 1),
        ("100", 0),
        ("335", 0),
    ]


def test_time_window_can_cross_midnight(client, schedule, lines):
    tram_41, _ = lines
    for scheduled, delay in [(time(23, 30), 10), (time(0, 30), 20), (time(12, 0), 999)]:
        schedule.arrival(tram_41, delay, today(), stop_id=STOP, scheduled_time=scheduled)

    total = get_stats(client, time_from="22:00", time_to="02:00")["total"]

    assert total["observation_count"] == 2
    assert total["mean_delay_seconds"] == pytest.approx(15.0)


@pytest.mark.parametrize(("time_from", "time_to", "count"), [("07:00", "08:00", 1), ("05:00", "06:00", 0)])
def test_time_window_is_in_bucharest_time(client, schedule, lines, time_from, time_to, count):
    tram_41, _ = lines
    schedule.arrival(tram_41, 10, today(), stop_id=STOP, scheduled_time=time(7, 30))  # 05:30 UTC in winter

    total = get_stats(client, time_from=time_from, time_to=time_to)["total"]

    assert total["observation_count"] == count


def test_time_window_on_the_scheduled_not_the_observed_time(client, schedule, lines):
    tram_41, _ = lines
    schedule.arrival(tram_41, 300, today(), stop_id=STOP, scheduled_time=time(8, 58))  # came at 09:03

    assert get_stats(client, time_from="07:00", time_to="09:00")["total"]["observation_count"] == 1


@pytest.mark.parametrize("params", [{"time_from": "07:00"}, {"time_to": "09:00"}])
def test_time_window_needs_both_ends(client, stop, params):
    assert client.get(f"/api/stops/{STOP}/stats", params=params).status_code == 422


def test_empty_time_window_is_rejected(client, stop):
    response = client.get(f"/api/stops/{STOP}/stats", params={"time_from": "07:00", "time_to": "07:00"})

    assert response.status_code == 422


@pytest.mark.parametrize(
    ("time_from", "time_to"),
    [("07:00Z", "09:00"), ("07:00", "09:00+02:00"), ("07:00+02:00", "09:00+02:00")],
)
def test_time_with_a_time_zone_is_rejected(client, stop, time_from, time_to):
    """The window is always Bucharest time."""
    response = client.get(f"/api/stops/{STOP}/stats", params={"time_from": time_from, "time_to": time_to})

    assert response.status_code == 422


def test_invalid_time_is_rejected(client, stop):
    response = client.get(f"/api/stops/{STOP}/stats", params={"time_from": "25:00", "time_to": "09:00"})

    assert response.status_code == 422


# --- no data ---


def test_no_data_in_range_gives_an_explicit_message(client, schedule, lines):
    tram_41, _ = lines
    schedule.arrival(tram_41, 60, today(), stop_id=STOP, scheduled_time=time(18, 0))

    body = get_stats(client, time_from="07:00", time_to="09:00")

    assert body["message"] == "Nu există date pentru intervalul selectat."
    assert body["total"]["observation_count"] == 0
    assert body["total"]["mean_delay_seconds"] is None
    assert [entry["short_name"] for entry in body["lines"]] == ["41", "100", "335"]


def test_stop_comes_from_the_newest_schedule_version(client, db_session, stop):
    newer = Schedule(db_session, "6.42.0")
    newer.stop(STOP, "Piata Unirii 2")

    assert get_stats(client)["name"] == "Piata Unirii 2"


def test_unknown_stop_is_not_found(client, stop):
    assert client.get("/api/stops/NOPE/stats").status_code == 404
