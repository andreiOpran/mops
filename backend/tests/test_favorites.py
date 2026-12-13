"""Favorite lines and stations of an account and their dashboard
(/api/favorites, US-15)."""

from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Favorite
from tests.factories import BUCHAREST, BUS, TRAM, Schedule

PASSWORD = "parola-sigura"


def today() -> date:
    return datetime.now(BUCHAREST).date()


class Device:
    """A logged-in browser: calls the API with its own access token."""

    def __init__(self, client, session: dict):
        self.client = client
        self.headers = {"Authorization": f"Bearer {session['access_token']}"}

    def request(self, method: str, path: str):
        return self.client.request(method, f"/api/favorites{path}", headers=self.headers)

    def add(self, path: str) -> int:
        return self.request("PUT", path).status_code

    def remove(self, path: str) -> int:
        return self.request("DELETE", path).status_code

    def favorites(self) -> dict:
        response = self.request("GET", "")
        assert response.status_code == 200, response.text
        return response.json()

    def dashboard(self) -> dict:
        response = self.request("GET", "/stats")
        assert response.status_code == 200, response.text
        return response.json()


def register(client, email: str) -> Device:
    response = client.post("/api/auth/register", json={"email": email, "password": PASSWORD})
    assert response.status_code == 201, response.text
    return Device(client, response.json())


def log_in(client, email: str) -> Device:
    response = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return Device(client, response.json())


@pytest.fixture
def ana(client) -> Device:
    return register(client, "ana@example.com")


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
    to_unirii = schedule.trip(tram, 0, "Piata Unirii", [ghencea, unirii_a])
    to_ghencea = schedule.trip(tram, 1, "Ghencea", [unirii_b, ghencea])
    bus_trip = schedule.trip(schedule.route("410", BUS), 0, "Piata Unirii", [ghencea, unirii_a])
    return to_unirii, to_ghencea, bus_trip


# --- add and remove ---


@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", ""), ("GET", "/stats"), ("PUT", "/lines/R41"), ("DELETE", "/lines/R41"),
     ("PUT", "/stations/A"), ("DELETE", "/stations/A")],
)  # fmt: skip
def test_favorites_need_an_account(client, network, method, path):
    assert client.request(method, f"/api/favorites{path}").status_code == 401


def test_a_new_account_has_no_favorites(ana):
    assert ana.favorites() == {"lines": [], "stations": []}


def test_lines_and_stations_are_kept_in_the_order_added(ana, network):
    assert [ana.add(p) for p in ("/lines/R410", "/stations/C", "/lines/R41", "/stations/A")] == [204] * 4

    assert ana.favorites() == {"lines": ["R410", "R41"], "stations": ["C", "A"]}


def test_adding_twice_keeps_one(ana, network):
    for path in ("/lines/R41", "/stations/A") * 2:
        assert ana.add(path) == 204

    assert ana.favorites() == {"lines": ["R41"], "stations": ["A"]}


def test_a_favorite_can_be_removed(ana, network):
    for path in ("/lines/R41", "/lines/R410", "/stations/A", "/stations/C"):
        ana.add(path)

    assert ana.remove("/lines/R41") == 204
    assert ana.remove("/stations/A") == 204

    assert ana.favorites() == {"lines": ["R410"], "stations": ["C"]}


def test_removing_something_that_is_not_a_favorite_changes_nothing(ana, network):
    ana.add("/lines/R41")

    assert ana.remove("/lines/R410") == 204
    assert ana.remove("/stations/NOPE") == 204

    assert ana.favorites() == {"lines": ["R41"], "stations": []}


@pytest.mark.parametrize(
    ("path", "message"), [("/lines/NOPE", "Linia nu există."), ("/stations/NOPE", "Stația nu există.")]
)
def test_an_unknown_line_or_station_cannot_be_added(ana, network, path, message):
    response = ana.request("PUT", path)

    assert response.status_code == 404
    assert response.json()["detail"] == message


def test_an_account_has_at_most_50_favorites(ana, schedule):
    for n in range(51):
        schedule.route(str(100 + n))
    for n in range(50):
        assert ana.add(f"/lines/R{100 + n}") == 204

    response = ana.request("PUT", "/lines/R150")

    assert response.status_code == 409
    assert response.json()["detail"] == "Puteți avea cel mult 50 de favorite."
    assert ana.add("/lines/R100") == 204  # already there


# --- stations are places, whichever platform names them (decision 19) ---


def test_a_platform_stands_for_its_station(ana, network):
    ana.add("/stations/B")
    ana.add("/stations/A")

    assert ana.favorites()["stations"] == ["A"]


def test_a_favorite_station_is_kept_when_a_new_timetable_changes_its_id(ana, db_session, network):
    ana.add("/stations/A")
    newest = Schedule(db_session, "6.42.0")
    # a new platform with a smaller code now names the station
    platforms = [newest.stop(code, "Piata Unirii", lat=44.430) for code in ("0", "A", "B")]
    newest.trip(newest.route("41", TRAM), 0, "Piata Unirii", platforms)

    assert ana.favorites()["stations"] == ["0"]
    assert [s["station_id"] for s in ana.dashboard()["stations"]] == ["0"]
    ana.add("/stations/0")
    assert ana.favorites()["stations"] == ["0"]
    ana.remove("/stations/0")
    assert ana.favorites()["stations"] == []


# --- accounts, sessions, devices ---


def test_each_account_has_its_own_favorites(client, ana, network):
    dan = register(client, "dan@example.com")
    ana.add("/lines/R41")
    dan.add("/lines/R410")

    assert ana.favorites()["lines"] == ["R41"]
    assert dan.favorites()["lines"] == ["R410"]
    dan.remove("/lines/R41")
    assert ana.favorites()["lines"] == ["R41"]


def test_favorites_are_there_after_logging_out_and_in_again(client, ana, network):
    ana.add("/lines/R41")
    client.post("/api/auth/logout")
    assert ana.request("GET", "").status_code == 401

    assert log_in(client, "ana@example.com").favorites()["lines"] == ["R41"]


def test_two_devices_see_the_same_favorites(client, ana, network):
    phone = log_in(client, "ana@example.com")

    ana.add("/lines/R41")
    phone.add("/stations/A")

    assert ana.favorites() == phone.favorites() == {"lines": ["R41"], "stations": ["A"]}


def test_deleting_the_account_deletes_its_favorites(client, ana, network, db_session: Session):
    dan = register(client, "dan@example.com")
    ana.add("/lines/R41")
    ana.add("/stations/A")
    dan.add("/lines/R41")

    response = client.request("DELETE", "/api/auth/me", json={"password": PASSWORD}, headers=ana.headers)

    assert response.status_code == 204
    assert db_session.scalar(select(func.count()).select_from(Favorite)) == 1


# --- dashboard ---


def test_the_dashboard_shows_a_line_with_both_directions(ana, schedule, network):
    to_unirii, to_ghencea, bus_trip = network
    for delay in (0, 60, 120, 180):
        schedule.arrival(to_unirii, delay, today(), stop_id="A")
    schedule.arrival(to_ghencea, 640, today(), stop_id="C")
    schedule.arrival(bus_trip, 3000, today(), stop_id="A")  # not a favorite
    ana.add("/lines/R41")

    body = ana.dashboard()

    assert (body["date_from"], body["date_to"]) == ((today() - timedelta(days=6)).isoformat(), today().isoformat())
    assert body["stations"] == []
    assert body["lines"] == [
        {
            "route_id": "R41",
            "short_name": "41",
            "vehicle_type": "tram",
            "color": "BE1622",
            "observation_count": 5,
            "mean_delay_seconds": pytest.approx(200.0),  # 1000 / 5
            "median_delay_seconds": pytest.approx(120.0),
            "p90_delay_seconds": pytest.approx(456.0),  # 180 + 0.6 * (640 - 180)
            "on_time_pct": pytest.approx(80.0),
        }
    ]


def test_the_dashboard_shows_a_station_with_all_lines_and_platforms(ana, schedule, network):
    to_unirii, to_ghencea, bus_trip = network
    schedule.arrival(to_unirii, 60, today(), stop_id="A")
    schedule.arrival(bus_trip, 120, today(), stop_id="A")
    schedule.arrival(to_ghencea, 420, today(), stop_id="B")
    schedule.arrival(to_ghencea, 3000, today(), stop_id="C")  # another station
    ana.add("/stations/A")

    assert ana.dashboard()["stations"] == [
        {
            "station_id": "A",
            "name": "Piata Unirii",
            "description": "Bucuresti",
            "observation_count": 3,
            "mean_delay_seconds": pytest.approx(200.0),
            "median_delay_seconds": pytest.approx(120.0),
            "p90_delay_seconds": pytest.approx(360.0),  # 120 + 0.8 * (420 - 120)
            "on_time_pct": pytest.approx(200 / 3),
        }
    ]


def test_the_dashboard_keeps_favorites_without_arrivals(ana, network):
    ana.add("/lines/R41")
    ana.add("/stations/A")

    body = ana.dashboard()

    for favorite in (body["lines"][0], body["stations"][0]):
        assert favorite["observation_count"] == 0
        assert favorite["median_delay_seconds"] is None
        assert favorite["on_time_pct"] is None


def test_the_dashboard_keeps_the_order_added(ana, schedule, network):
    to_unirii, _, bus_trip = network
    schedule.arrival(to_unirii, 60, today(), stop_id="A")
    schedule.arrival(bus_trip, 60, today(), stop_id="C")
    for path in ("/lines/R410", "/stations/C", "/lines/R41", "/stations/A"):
        ana.add(path)

    body = ana.dashboard()

    assert [line["short_name"] for line in body["lines"]] == ["410", "41"]
    assert [station["name"] for station in body["stations"]] == ["Ghencea", "Piata Unirii"]


def test_the_dashboard_covers_the_last_7_days(ana, schedule, network):
    to_unirii, _, _ = network
    schedule.arrival(to_unirii, 60, today() - timedelta(days=6), stop_id="A")
    schedule.arrival(to_unirii, 600, today() - timedelta(days=7), stop_id="A")
    schedule.arrival(to_unirii, None, today(), stop_id="A")  # no delay calculated yet
    ana.add("/lines/R41")
    ana.add("/stations/A")

    body = ana.dashboard()

    assert [f["observation_count"] for f in (body["lines"][0], body["stations"][0])] == [1, 1]


def test_favorites_missing_from_the_newest_timetable_stay_and_can_be_removed(ana, db_session, network):
    ana.add("/lines/R41")
    ana.add("/stations/C")
    Schedule(db_session, "6.42.0")  # without any line or stop

    body = ana.dashboard()

    assert [line["short_name"] for line in body["lines"]] == ["41"]
    assert [station["name"] for station in body["stations"]] == ["Ghencea"]
    ana.remove("/stations/C")
    assert ana.favorites()["stations"] == []


def test_favorites_are_not_in_the_public_api_documentation(client):
    # like the accounts: they serve the web app only
    paths = client.app.openapi()["paths"]

    assert not [path for path in paths if path.startswith("/api/favorites")]
    assert client.get("/api/favorites").status_code == 401
