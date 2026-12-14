from datetime import UTC, date, datetime, timedelta

from app.delays.schedule import scheduled_at
from app.live_arrivals import FeedSnapshot, TripEstimate
from app.models import StopTime
from app.transit import BUCHAREST
from tests.factories import Schedule


def _station_schedule(session, service_date: date, now: datetime):
    schedule = Schedule(session, "live-test")
    route = schedule.route("41", route_type=0)
    schedule.service.monday = schedule.service.tuesday = schedule.service.wednesday = True
    schedule.service.thursday = schedule.service.friday = schedule.service.saturday = schedule.service.sunday = True
    session.flush()
    stop = schedule.stop("S1", "Piața Unirii")
    trip = schedule.trip(route, direction_id=0, headsign="Ghencea", stops=[stop])
    scheduled = now + timedelta(minutes=12)
    seconds = round((scheduled - scheduled_at(service_date, 0)).total_seconds())
    session.query(StopTime).filter_by(trip_pk=trip.id, stop_sequence=0).update({"arrival_seconds": seconds})
    session.flush()
    return schedule, trip, stop, scheduled


def test_live_station_arrivals_use_trip_update_estimate(client, db_session, monkeypatch):
    now = datetime.now(UTC)
    service_date = now.astimezone(BUCHAREST).date()
    _, trip, stop, scheduled = _station_schedule(db_session, service_date, now)
    estimate = scheduled + timedelta(minutes=5)
    snapshot = FeedSnapshot(
        header_time=now,
        estimates={(service_date, trip.trip_id, 0): TripEstimate(service_date, trip.trip_id, stop.stop_id, 0, estimate)},
    )
    monkeypatch.setattr("app.live_arrivals._get_feed", lambda _now: (snapshot, None))

    response = client.get("/api/stations/S1/arrivals")

    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "realtime"
    assert body["arrivals"][0]["headsign"] == "Ghencea"
    assert body["arrivals"][0]["source"] == "realtime"
    assert body["arrivals"][0]["delay_seconds"] == 300
    assert body["arrivals"][0]["status"] == "late"


def test_live_station_arrivals_fall_back_to_schedule(client, db_session, monkeypatch):
    now = datetime.now(UTC)
    service_date = now.astimezone(BUCHAREST).date()
    _, _, _, scheduled = _station_schedule(db_session, service_date, now)
    monkeypatch.setattr("app.live_arrivals._get_feed", lambda _now: (None, "feed unavailable"))

    response = client.get("/api/stations/S1/arrivals")

    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "schedule"
    assert "orarul" in body["message"].lower()
    assert body["arrivals"][0]["source"] == "schedule"
    assert body["arrivals"][0]["delay_seconds"] == 0
    stored = datetime.fromisoformat(body["arrivals"][0]["scheduled_at"])
    assert abs((stored - scheduled).total_seconds()) <= 1


def test_live_station_arrivals_reject_unknown_station(client, monkeypatch):
    monkeypatch.setattr("app.live_arrivals._get_feed", lambda _now: (None, "offline"))
    response = client.get("/api/stations/unknown/arrivals")
    assert response.status_code == 404
