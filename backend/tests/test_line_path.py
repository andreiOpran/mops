"""Where a line runs, for the map (GET /api/lines/{route_id}/path)."""

from sqlalchemy.orm import Session

from tests.factories import TRAM, Schedule


def test_stops_of_each_direction_in_order_from_the_longest_trip(client, db_session: Session):
    s = Schedule(db_session, "6.41.1")
    a, b, c = s.stop("A", "Ghencea"), s.stop("B", "Mijloc"), s.stop("C", "Piata Presei")
    route = s.route("41", TRAM)
    s.trip(route, 0, "Mijloc", [a, b])  # short turn
    s.trip(route, 0, "Piata Presei", [a, b, c])
    s.trip(route, 1, "Ghencea", [c, b, a])

    body = client.get(f"/api/lines/{route.route_id}/path").json()

    assert body["short_name"] == "41"
    assert [(d["direction_id"], d["headsign"], [x["stop_id"] for x in d["stops"]]) for d in body["directions"]] == [
        (0, "Piata Presei", ["A", "B", "C"]),
        (1, "Ghencea", ["C", "B", "A"]),
    ]
    assert body["directions"][0]["stops"][0] == {"stop_id": "A", "name": "Ghencea", "lat": 44.4, "lon": 26.1}


def test_unknown_line_is_not_found(client):
    assert client.get("/api/lines/NOPE/path").status_code == 404
