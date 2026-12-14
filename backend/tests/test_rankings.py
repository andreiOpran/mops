"""Most delayed lines and stations over a period (GET /api/rankings, US-13)."""

from datetime import date, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from tests.factories import BUCHAREST, BUS, TRAM, Schedule


def today() -> date:
    return datetime.now(BUCHAREST).date()


def get_rankings(client, **params) -> dict:
    """The tests use a few arrivals per line, so they lower the minimum to 1."""
    response = client.get("/api/rankings", params={"min_observations": 1, **params})
    assert response.status_code == 200, response.text
    return response.json()


def line_names(body: dict) -> list[str]:
    return [line["short_name"] for line in body["lines"]]


def station_names(body: dict) -> list[str]:
    return [station["name"] for station in body["stations"]]


@pytest.fixture
def schedule(db_session: Session) -> Schedule:
    return Schedule(db_session, "6.41.1")


@pytest.fixture
def network(schedule: Schedule):
    """Tram 41 (both directions) and bus 410; Unirii has two platforms, A and B."""
    unirii_a = schedule.stop("A", "Piata Unirii", "Bd. Regina Maria, Bucuresti", lat=44.430)
    unirii_b = schedule.stop("B", "Piata Unirii", "Bd. Unirii, Bucuresti", lat=44.431)
    ghencea = schedule.stop("C", "Ghencea", "Bd. Ghencea, Bucuresti", lat=44.480)
    tram = schedule.route("41", TRAM, color="BE1622")
    bus = schedule.route("410", BUS)
    to_unirii = schedule.trip(tram, 0, "Piata Unirii", [ghencea, unirii_a])
    to_ghencea = schedule.trip(tram, 1, "Ghencea", [unirii_b, ghencea])
    bus_trip = schedule.trip(bus, 0, "Piata Unirii", [ghencea, unirii_a])
    return to_unirii, to_ghencea, bus_trip


# --- lines ---


def test_lines_are_ranked_by_mean_delay(client, schedule, network):
    to_unirii, _, bus_trip = network
    for delay in (60, 120):
        schedule.arrival(to_unirii, delay, today(), stop_id="A")
    for delay in (200, 400):
        schedule.arrival(bus_trip, delay, today(), stop_id="A")

    assert line_names(get_rankings(client)) == ["410", "41"]


def test_a_line_covers_both_directions(client, schedule, network):
    to_unirii, to_ghencea, _ = network
    for delay in (0, 60, 120):
        schedule.arrival(to_unirii, delay, today(), stop_id="A")
    schedule.arrival(to_ghencea, 420, today(), stop_id="C")

    assert get_rankings(client)["lines"] == [
        {
            "route_id": "R41",
            "short_name": "41",
            "vehicle_type": "tram",
            "color": "BE1622",
            "termini": ["Piata Unirii", "Ghencea"],
            "observation_count": 4,
            "mean_delay_seconds": pytest.approx(150.0),  # 600 / 4
            "on_time_pct": pytest.approx(75.0),  # 0, 60, 120
        }
    ]


def test_only_the_first_10_lines_are_returned(client, schedule):
    for n in range(12):
        trip = schedule.trip(schedule.route(str(100 + n)), 0, "Capat")
        schedule.arrival(trip, n * 10, today())

    # 111 has the highest delay, 100 and 101 are left out
    assert line_names(get_rankings(client)) == [str(n) for n in range(111, 101, -1)]


def test_with_equal_delays_the_line_with_more_observations_comes_first(client, schedule, network):
    to_unirii, _, bus_trip = network
    schedule.arrival(to_unirii, 90, today(), stop_id="A")
    for _ in range(2):
        schedule.arrival(bus_trip, 90, today(), stop_id="A")

    assert line_names(get_rankings(client)) == ["410", "41"]


def test_a_line_is_described_by_the_newest_schedule_version(client, db_session, schedule):
    trip = schedule.trip(schedule.route("41", TRAM, color="000000"), 0, "Ghencea")
    schedule.arrival(trip, 60, today())
    Schedule(db_session, "6.42.0").route("41", TRAM, color="BE1622")

    lines = get_rankings(client)["lines"]

    assert [line["color"] for line in lines] == ["BE1622"]


def test_the_route_ends_come_from_the_newest_schedule_version(client, db_session, schedule):
    trip = schedule.trip(schedule.route("41", TRAM), 0, "Ghencea")
    schedule.arrival(trip, 60, today())
    newest = Schedule(db_session, "6.42.0")
    route = newest.route("41", TRAM)
    newest.trip(route, 1, "Ghencea")
    newest.trip(route, 0, "Piata Presei")

    assert get_rankings(client)["lines"][0]["termini"] == ["Piata Presei", "Ghencea"]


def test_each_line_has_its_own_route_ends(client, schedule, network):
    to_unirii, _, bus_trip = network
    schedule.arrival(bus_trip, 120, today(), stop_id="A")
    schedule.arrival(to_unirii, 60, today(), stop_id="A")

    ends = {line["short_name"]: line["termini"] for line in get_rankings(client)["lines"]}

    assert ends == {"410": ["Piata Unirii"], "41": ["Piata Unirii", "Ghencea"]}


# --- stations ---


def test_stations_are_ranked_by_mean_delay(client, schedule, network):
    to_unirii, _, _ = network
    schedule.arrival(to_unirii, 60, today(), stop_id="C")
    schedule.arrival(to_unirii, 180, today(), stop_id="A")

    assert station_names(get_rankings(client)) == ["Piata Unirii", "Ghencea"]


def test_a_station_covers_all_its_platforms(client, schedule, network):
    to_unirii, to_ghencea, _ = network
    # 3 arrivals on platform A (mean 100) and 1 on B (500): the mean of all four
    # arrivals is 200, the mean of the two platforms would be 300
    for delay in (60, 90, 150):
        schedule.arrival(to_unirii, delay, today(), stop_id="A")
    schedule.arrival(to_ghencea, 500, today(), stop_id="B")

    assert get_rankings(client)["stations"] == [
        {
            "station_id": "A",
            "name": "Piata Unirii",
            "description": "Bucuresti",
            "observation_count": 4,
            "mean_delay_seconds": pytest.approx(200.0),
            "on_time_pct": pytest.approx(75.0),
        }
    ]


def test_only_the_first_10_stations_are_returned(client, schedule):
    stops = [schedule.stop(f"P{n:02}", f"Statia {n:02}") for n in range(12)]
    trip = schedule.trip(schedule.route("41", TRAM), 0, "Capat", stops)
    for n, stop in enumerate(stops):
        schedule.arrival(trip, n * 10, today(), stop_id=stop.stop_id)

    assert station_names(get_rankings(client)) == [f"Statia {n:02}" for n in range(11, 1, -1)]


def test_a_stop_missing_from_the_newest_schedule_is_left_out(client, db_session, schedule, network):
    # the station page it would link to does not exist any more
    to_unirii, _, _ = network
    schedule.arrival(to_unirii, 300, today(), stop_id="A")
    schedule.arrival(to_unirii, 60, today(), stop_id="C")
    newest = Schedule(db_session, "6.42.0")
    ghencea = newest.stop("C", "Ghencea", lat=44.480)
    newest.trip(newest.route("41", TRAM), 0, "Ghencea", [ghencea])

    body = get_rankings(client)

    assert station_names(body) == ["Ghencea"]
    assert body["lines"][0]["observation_count"] == 2  # the line keeps both


# --- more than 10 ---


@pytest.fixture
def twelve(schedule: Schedule) -> None:
    """Lines 100-111 and stations 00-11; the higher the number, the later."""
    for n in range(12):
        stop = schedule.stop(f"P{n:02}", f"Statia {n:02}")
        trip = schedule.trip(schedule.route(str(100 + n)), 0, "Capat", [stop])
        schedule.arrival(trip, n * 10, today(), stop_id=stop.stop_id)


def test_more_can_be_asked_for(client, twelve):
    body = get_rankings(client, limit=11)

    assert line_names(body) == [str(n) for n in range(111, 100, -1)]
    assert station_names(body) == [f"Statia {n:02}" for n in range(11, 0, -1)]


def test_the_answer_says_how_many_are_ranked_in_total(client, twelve):
    body = get_rankings(client)
    assert (len(body["lines"]), body["line_count"]) == (10, 12)
    assert (len(body["stations"]), body["station_count"]) == (10, 12)

    # those below the minimum can't be reached by asking for more
    body = get_rankings(client, min_observations=2, limit=100)
    assert (body["line_count"], body["station_count"]) == (0, 0)


def test_a_limit_above_the_total_returns_everything(client, twelve):
    body = get_rankings(client, limit=5000)

    assert len(body["lines"]) == 12
    assert len(body["stations"]) == 12


@pytest.mark.parametrize("limit", [0, 5001])
def test_a_limit_out_of_range_is_refused(client, limit):
    assert client.get("/api/rankings", params={"limit": limit}).status_code == 422


# --- minimum number of observations ---


def test_below_the_minimum_a_line_is_not_ranked(client, schedule, network):
    to_unirii, _, bus_trip = network
    schedule.arrival(bus_trip, 3600, today(), stop_id="A")  # one very late bus
    for delay in (30, 60, 90):
        schedule.arrival(to_unirii, delay, today(), stop_id="C")

    body = get_rankings(client, min_observations=3)

    assert line_names(body) == ["41"]
    assert station_names(body) == ["Ghencea"]


def test_the_platforms_of_a_station_reach_the_minimum_together(client, schedule, network):
    to_unirii, to_ghencea, _ = network
    schedule.arrival(to_unirii, 60, today(), stop_id="A")
    schedule.arrival(to_ghencea, 60, today(), stop_id="B")

    assert station_names(get_rankings(client, min_observations=2)) == ["Piata Unirii"]


def test_the_minimum_is_100_by_default(client, schedule, network):
    to_unirii, _, bus_trip = network
    for _ in range(100):
        schedule.arrival(to_unirii, 60, today(), stop_id="C")
    for _ in range(99):
        schedule.arrival(bus_trip, 120, today(), stop_id="A")

    body = client.get("/api/rankings").json()

    assert body["min_observations"] == 100
    assert line_names(body) == ["41"]
    assert station_names(body) == ["Ghencea"]
    assert body["message"] is None


def test_a_minimum_below_1_is_refused(client):
    assert client.get("/api/rankings", params={"min_observations": 0}).status_code == 422


def test_when_nothing_reaches_the_minimum_the_message_says_so(client, schedule, network):
    schedule.arrival(network[0], 60, today(), stop_id="A")

    body = get_rankings(client, min_observations=2)

    assert body["lines"] == []
    assert body["stations"] == []
    assert body["message"] == "Prea puține observații în intervalul selectat."


# --- period ---


def test_only_the_chosen_days_count(client, schedule, network):
    to_unirii, _, bus_trip = network
    day = date(2026, 11, 10)
    schedule.arrival(to_unirii, 60, day, stop_id="C")
    schedule.arrival(to_unirii, 120, day + timedelta(days=1), stop_id="C")
    schedule.arrival(to_unirii, 900, day + timedelta(days=2), stop_id="C")
    schedule.arrival(bus_trip, 900, day - timedelta(days=1), stop_id="A")

    body = get_rankings(client, date_from="2026-11-10", date_to="2026-11-11")

    assert (body["date_from"], body["date_to"]) == ("2026-11-10", "2026-11-11")
    assert line_names(body) == ["41"]
    assert body["lines"][0]["mean_delay_seconds"] == pytest.approx(90.0)
    assert station_names(body) == ["Ghencea"]
    assert body["stations"][0]["mean_delay_seconds"] == pytest.approx(90.0)


def test_the_last_7_days_by_default(client):
    body = get_rankings(client)

    assert body["date_from"] == (today() - timedelta(days=6)).isoformat()
    assert body["date_to"] == today().isoformat()


def test_a_reversed_range_is_refused(client):
    params = {"date_from": "2026-11-11", "date_to": "2026-11-10"}

    assert client.get("/api/rankings", params=params).status_code == 422


def test_the_range_is_limited_to_31_days(client):
    # the whole network is read, as in the unfiltered export
    longest = {"date_from": "2026-11-01", "date_to": "2026-12-01"}
    too_long = {"date_from": "2026-11-01", "date_to": "2026-12-02"}

    assert client.get("/api/rankings", params=longest).status_code == 200
    assert client.get("/api/rankings", params=too_long).status_code == 422


def test_arrivals_without_a_delay_do_not_count(client, schedule, network):
    to_unirii, _, _ = network
    schedule.arrival(to_unirii, None, today(), stop_id="C")
    schedule.arrival(to_unirii, 60, today(), stop_id="C")

    body = get_rankings(client)

    assert body["lines"][0]["observation_count"] == 1
    assert body["stations"][0]["observation_count"] == 1


def test_without_arrivals_there_is_a_message(client):
    body = get_rankings(client)

    assert body["lines"] == []
    assert body["stations"] == []
    assert body["message"] == "Nu există date pentru intervalul selectat."
