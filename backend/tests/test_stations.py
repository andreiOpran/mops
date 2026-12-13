"""Stations: the platforms of one place grouped together (app/stations.py,
GET /api/stations, GET /api/stations/{id}/stats, stations in search)."""

from datetime import datetime

import pytest
from sqlalchemy.orm import Session

from app.stations import Platform, group_platforms
from app.transit import BUCHAREST
from tests.factories import BUS, METRO, TRAM, Schedule

# 0.001° of latitude is about 111 m.
LAT, LON = 44.43, 26.10


def platform(stop_id: str, name: str, north_m: float = 0, description: str | None = None) -> Platform:
    return Platform(stop_id, name, description, LAT + north_m / 111_200, LON)


def ids(stations) -> list[list[str]]:
    return [s.stop_ids for s in stations]


# --- grouping ----------------------------------------------------------------------


def test_same_name_close_together_is_one_station():
    stations = group_platforms([platform("1", "Piata Unirii"), platform("2", "Piata Unirii", 300)])

    assert ids(stations) == [["1", "2"]]


def test_case_and_diacritics_do_not_matter():
    stations = group_platforms([platform("1", "Piața Unirii"), platform("2", "PIATA  unirii", 100)])

    assert ids(stations) == [["1", "2"]]


def test_same_name_far_apart_stays_apart():
    # "1 Decembrie 1918" exists in Bucharest and in Ilfov
    stations = group_platforms([platform("1", "1 Decembrie 1918"), platform("2", "1 Decembrie 1918", 2_000)])

    assert ids(stations) == [["1"], ["2"]]


def test_different_names_stay_apart_even_when_close():
    stations = group_platforms([platform("1", "Lujerului"), platform("2", "M Lujerului", 50)])

    assert ids(stations) == [["1"], ["2"]]


def test_stops_along_a_long_street_do_not_chain():
    # each one within 400 m of the next, but 0 .. 900 m is wider than 550 m
    street = [platform(str(i), "Calea Mosilor", i * 300) for i in range(4)]

    stations = group_platforms(street)

    assert all(len(s.platforms) <= 2 for s in stations)
    assert sorted(sum(ids(stations), [])) == ["0", "1", "2", "3"]


def test_station_takes_the_smallest_id_the_spelling_with_diacritics_and_the_centre():
    stations = group_platforms([platform("7", "Piata Unirii", 200), platform("3", "Piața Unirii")])

    station = stations[0]
    assert station.station_id == "3"
    assert station.name == "Piața Unirii"
    assert station.lat == pytest.approx(LAT + 100 / 111_200)


def test_description_is_the_common_locality_or_the_street_of_a_single_platform():
    two = group_platforms(
        [
            platform("1", "Piata Unirii", description="Bd. Regina Maria, Bucuresti"),
            platform("2", "Piata Unirii", 100, description="Bd. Unirii, Bucuresti"),
        ]
    )
    one = group_platforms([platform("9", "Ghencea", description="Bd. Ghencea, Bucuresti")])

    assert two[0].description == "Bucuresti"
    assert one[0].description == "Bd. Ghencea, Bucuresti"


# --- API ---------------------------------------------------------------------------------


@pytest.fixture
def unirii(db_session: Session):
    """Piata Unirii on two platforms (one per direction of tram 41), a metro
    platform of the same name, and bus 410 on the first platform only."""
    s = Schedule(db_session, "6.41.1")
    north = s.stop("A", "Piata Unirii", "Bd. Regina Maria, Bucuresti", lat=LAT, lon=LON)
    south = s.stop("B", "Piața Unirii", "Bd. Unirii, Bucuresti", lat=LAT + 0.002, lon=LON)
    other = s.stop("C", "Ghencea", "Bd. Ghencea, Bucuresti", lat=LAT + 0.05, lon=LON)
    metro = s.stop("M", "Piața Unirii", lat=LAT + 0.001, lon=LON)
    tram = s.route("41", TRAM, color="BE1622")
    to_presei = s.trip(tram, 0, "Piata Presei", [other, north])
    to_ghencea = s.trip(tram, 1, "Ghencea", [south, other])
    s.trip(s.route("410", BUS), 0, "Bucur Obor", [north])
    s.trip(s.route("M2", METRO), 0, "Pipera", [metro])
    return s, to_presei, to_ghencea


def test_stations_for_the_map(client, unirii):
    body = client.get("/api/stations").json()

    assert [(s["station_id"], s["name"], s["platform_count"]) for s in body] == [
        ("A", "Piața Unirii", 2),
        ("C", "Ghencea", 1),
    ]


def test_station_stats_show_each_line_and_direction_across_platforms(client, unirii):
    s, to_presei, to_ghencea = unirii
    today = datetime.now(BUCHAREST).date()
    s.arrival(to_presei, 60, today, stop_id="A")
    s.arrival(to_ghencea, 120, today, stop_id="B")

    body = client.get("/api/stations/A/stats").json()

    assert body["name"] == "Piața Unirii"
    assert [(line["short_name"], line["headsign"], line["observation_count"]) for line in body["lines"]] == [
        ("41", "Piata Presei", 1),
        ("41", "Ghencea", 1),
        ("410", "Bucur Obor", 0),  # in the timetable, not observed
    ]
    assert [p["stop_id"] for p in body["platforms"]] == ["A", "B"]
    assert body["message"] is None


def test_station_without_arrivals_has_the_no_data_message(client, unirii):
    body = client.get("/api/stations/A/stats").json()

    assert body["message"] is not None
    assert len(body["lines"]) == 3


def test_unknown_station_is_not_found(client, unirii):
    assert client.get("/api/stations/NOPE/stats").status_code == 404


def test_search_returns_each_station_once(client, unirii):
    body = client.get("/api/search", params={"q": "piata unirii"}).json()

    assert sorted(s["stop_id"] for s in body["stops"]) == ["A", "B"]
    assert [(s["station_id"], s["platform_count"]) for s in body["stations"]] == [("A", 2)]
