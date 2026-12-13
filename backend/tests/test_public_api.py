"""Public API (US-16): the recorded arrivals as JSON, in pages
(GET /api/arrivals), and the public documentation."""

from datetime import date, datetime, time, timedelta

import pytest
from sqlalchemy.orm import Session

from tests.factories import BUCHAREST, TRAM, Schedule

URL = "/api/arrivals"
DAY = date(2026, 12, 7)
ON_DAY = {"date_from": "2026-12-07", "date_to": "2026-12-07"}


def today() -> date:
    return datetime.now(BUCHAREST).date()


def get_page(client, **params) -> dict:
    response = client.get(URL, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def get_all(client, **params) -> list[list[dict]]:
    """Follow next_cursor to the end, as a script would: the items of each page."""
    pages, cursor = [], {}
    while True:
        body = get_page(client, **params, **cursor)
        pages.append(body["items"])
        if body["next_cursor"] is None:
            return pages
        assert len(pages) < 50, "the pages do not end"
        cursor = {"cursor": body["next_cursor"]}


def keys(items: list[dict]) -> list[tuple]:
    return [(i["service_date"], i["trip_id"], i["stop_sequence"]) for i in items]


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


# --- arrivals ---


def test_an_arrival_has_the_same_fields_as_the_csv_export(client, schedule, lines):
    tram, _ = lines
    arrival = schedule.arrival(tram, 75, DAY, stop_id="SU1", scheduled_time=time(7, 58))
    arrival.vehicle_id = "V123"

    body = get_page(client, **ON_DAY)

    assert body == {
        "date_from": "2026-12-07",
        "date_to": "2026-12-07",
        "items": [
            {
                "service_date": "2026-12-07",
                "trip_id": tram.trip_id,
                "route_id": "R41",
                "route_short_name": "41",
                "stop_id": "SU1",
                "stop_name": "Piata Unirii",
                "stop_sequence": 0,
                "scheduled_at": "2026-12-07T07:58:00+02:00",
                "observed_at": "2026-12-07T07:59:15+02:00",
                "delay_seconds": 75,
                "method": "stopped_at",
                "vehicle_id": "V123",
            }
        ],
        "next_cursor": None,
    }


def test_an_arrival_without_a_delay_has_null_fields(client, schedule, lines):
    schedule.arrival(lines[0], None, DAY, stop_id="NOT-IN-THE-TIMETABLE")

    [item] = get_page(client, **ON_DAY)["items"]

    assert item["scheduled_at"] is None
    assert item["delay_seconds"] is None
    assert item["vehicle_id"] is None
    assert item["stop_name"] is None


def test_filters_by_line_and_stop(client, schedule, lines):
    tram, bus = lines
    schedule.arrival(tram, 0, DAY, stop_id="SU1")
    schedule.arrival(tram, 0, DAY, stop_id="OTHER")
    schedule.arrival(bus, 0, DAY, stop_id="SU1")

    def found(**filters) -> list[tuple]:
        return [(i["route_id"], i["stop_id"]) for i in get_page(client, **ON_DAY, **filters)["items"]]

    assert found(route_id="R41") == [("R41", "SU1"), ("R41", "OTHER")]
    assert found(stop_id="SU1") == [("R41", "SU1"), ("R335", "SU1")]
    assert found(route_id="R41", stop_id="SU1") == [("R41", "SU1")]


def test_only_the_chosen_days_are_returned(client, schedule, lines):
    for offset in (-1, 0, 1, 2):
        schedule.arrival(lines[0], 0, DAY + timedelta(days=offset))

    items = get_page(client, date_from="2026-12-07", date_to="2026-12-08")["items"]

    assert [i["service_date"] for i in items] == ["2026-12-07", "2026-12-08"]


def test_the_last_7_days_by_default(client):
    body = get_page(client)

    assert body["date_from"] == (today() - timedelta(days=6)).isoformat()
    assert body["date_to"] == today().isoformat()
    assert body["items"] == []
    assert body["next_cursor"] is None


def test_a_reversed_range_is_refused(client):
    assert client.get(URL, params={"date_from": "2026-12-08", "date_to": "2026-12-07"}).status_code == 422


@pytest.mark.parametrize(
    ("filters", "message"),
    [({"route_id": "NOPE"}, "Linia nu există."), ({"stop_id": "NOPE"}, "Stația nu există.")],
)
def test_an_unknown_line_or_stop_is_not_found(client, lines, filters, message):
    response = client.get(URL, params=filters)

    assert response.status_code == 404
    assert response.json()["detail"] == message


# --- pages ---


def test_the_pages_hold_every_arrival_once_in_order(client, schedule, lines):
    tram, bus = lines
    for day in (DAY, DAY + timedelta(days=1)):
        for trip in (tram, bus):
            for _ in range(3):
                schedule.arrival(trip, 0, day)

    pages = get_all(client, date_from="2026-12-07", date_to="2026-12-08", limit=5)

    # 12 arrivals; the pages end in the middle of a trip and of a day
    assert [len(page) for page in pages] == [5, 5, 2]
    everything = keys(sum(pages, []))
    assert len(set(everything)) == 12
    assert everything == sorted(everything)


def test_a_full_last_page_has_no_next_page(client, schedule, lines):
    for _ in range(4):
        schedule.arrival(lines[0], 0, DAY)

    assert [len(page) for page in get_all(client, **ON_DAY, limit=2)] == [2, 2]


def test_the_filters_hold_on_every_page(client, schedule, lines):
    tram, bus = lines
    for _ in range(3):
        schedule.arrival(tram, 0, DAY)
        schedule.arrival(bus, 0, DAY)

    pages = get_all(client, **ON_DAY, route_id="R41", limit=2)

    assert [item["route_id"] for item in sum(pages, [])] == ["R41"] * 3


def test_arrivals_added_meanwhile_do_not_shift_the_next_page(client, schedule, lines):
    tram, _ = lines
    for _ in range(4):
        schedule.arrival(tram, 0, DAY)
    params = {"date_from": "2026-12-06", "date_to": "2026-12-07", "limit": 2}
    first = get_page(client, **params)

    schedule.arrival(tram, 0, DAY - timedelta(days=1))  # sorts before the first page

    second = get_page(client, **params, cursor=first["next_cursor"])
    assert [i["stop_sequence"] for i in first["items"] + second["items"]] == [0, 1, 2, 3]


def test_a_page_has_100_arrivals_by_default(client, schedule, lines):
    for _ in range(101):
        schedule.arrival(lines[0], 0, DAY)

    body = get_page(client, **ON_DAY)

    assert len(body["items"]) == 100
    assert body["next_cursor"] is not None


@pytest.mark.parametrize("limit", [0, 1001])
def test_a_page_has_between_1_and_1000_arrivals(client, limit):
    assert client.get(URL, params={"limit": limit}).status_code == 422


@pytest.mark.parametrize("cursor", ["", "nonsense", "bm9uc2Vuc2U=", "ă"])
def test_a_cursor_not_given_by_the_api_is_refused(client, cursor):
    assert client.get(URL, params={"cursor": cursor}).status_code == 422


# --- documentation ---


def test_the_documentation_is_under_api(client):
    # the web server passes only /api/* to the backend
    page = client.get("/api/docs")

    assert page.status_code == 200
    assert "/api/openapi.json" in page.text


def test_only_read_only_endpoints_are_documented(client):
    paths = client.get("/api/openapi.json").json()["paths"]

    assert {"/api/arrivals", "/api/lines/{route_id}/stats", "/api/stations/{station_id}/stats"} <= paths.keys()
    assert {method for operations in paths.values() for method in operations} == {"get"}
    # accounts belong to the web app, not to the public API
    assert not [path for path in paths if path.startswith("/api/auth")]


def test_every_documented_endpoint_has_a_description(client):
    paths = client.get("/api/openapi.json").json()["paths"]

    assert [path for path, operations in paths.items() if not operations["get"].get("description")] == []
