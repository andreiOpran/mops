"""The list of stops shown on the map (GET /api/stops)."""

from sqlalchemy.orm import Session

from tests.factories import BUS, METRO, Schedule


def test_lists_stops_served_by_surface_transport(client, db_session: Session):
    s = Schedule(db_session, "6.41.1")
    unirii = s.stop("3570", "Piata Unirii", "Bd. Regina Maria, Bucuresti")
    metro = s.stop("14726R", "Piața Unirii 2 (M2)")
    s.stop("9999", "Unused")
    s.trip(s.route("410", BUS), 0, "Bucur Obor", [unirii])
    s.trip(s.route("M2", METRO), 0, "Pipera", [metro])

    response = client.get("/api/stops")

    assert response.status_code == 200
    assert response.json() == [
        {"stop_id": "3570", "name": "Piata Unirii", "description": "Bd. Regina Maria, Bucuresti", "lat": 44.4, "lon": 26.1}
    ]
    assert "max-age" in response.headers["cache-control"]


def test_only_the_latest_schedule_version(client, db_session: Session):
    old = Schedule(db_session, "6.40.0")
    old.trip(old.route("41"), 0, "Ghencea", [old.stop("OLD", "Old stop")])
    new = Schedule(db_session, "6.41.1")
    new.trip(new.route("41"), 0, "Ghencea", [new.stop("NEW", "New stop")])

    assert [s["stop_id"] for s in client.get("/api/stops").json()] == ["NEW"]


def test_no_timetable_gives_an_empty_list(client):
    assert client.get("/api/stops").json() == []
