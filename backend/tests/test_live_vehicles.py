from datetime import UTC, datetime, timedelta

import pytest

from app.delays.schedule import scheduled_at
from app.live_vehicles import StopEstimate, VehiclePosition, VehicleSnapshot
from app.models import StopTime
from app.transit import BUCHAREST
from tests.factories import Schedule


def _snapshot(db_session, now: datetime, delay_seconds: int | None):
    service_date = now.astimezone(BUCHAREST).date()
    schedule = Schedule(db_session, "live-vehicles-test")
    route = schedule.route("41", route_type=0, color="cc2233")
    current_stop = schedule.stop("S1", "Piața Unirii", lat=44.43, lon=26.10)
    next_stop = schedule.stop("S2", "Universitate", lat=44.435, lon=26.102)
    trip = schedule.trip(route, direction_id=0, headsign="Ghencea", stops=[current_stop, next_stop])
    scheduled = now + timedelta(minutes=12)
    seconds = round((scheduled - scheduled_at(service_date, 0)).total_seconds())
    db_session.query(StopTime).filter_by(trip_pk=trip.id, stop_sequence=1).update({"arrival_seconds": seconds})
    db_session.flush()

    estimates = {}
    if delay_seconds is not None:
        estimates[(service_date, trip.trip_id, 1)] = StopEstimate(
            stop_id=next_stop.stop_id,
            arrival_at=scheduled + timedelta(seconds=delay_seconds),
        )
    position = VehiclePosition(
        vehicle_id="V-123",
        trip_id=trip.trip_id,
        service_date=service_date,
        route_id=route.route_id,
        latitude=44.431,
        longitude=26.101,
        stop_id=current_stop.stop_id,
        stop_sequence=1,
        current_status=0,
        timestamp=now,
    )
    return VehicleSnapshot(now, (position,), estimates, estimates_header_time=now), next_stop


@pytest.mark.parametrize(("delay_seconds", "status"), [(0, "on_time"), (420, "minor_delay"), (720, "major_delay")])
def test_live_vehicles_use_next_stop_trip_update(client, db_session, monkeypatch, delay_seconds, status):
    now = datetime.now(UTC)
    snapshot, next_stop = _snapshot(db_session, now, delay_seconds)
    monkeypatch.setattr("app.live_vehicles._get_snapshot", lambda _now: (snapshot, None))

    response = client.get("/api/vehicles")

    assert response.status_code == 200
    body = response.json()
    vehicle = body["vehicles"][0]
    assert vehicle["short_name"] == "41"
    assert vehicle["headsign"] == "Ghencea"
    assert vehicle["next_stop"] == next_stop.name
    assert vehicle["delay_seconds"] == delay_seconds
    assert vehicle["status"] == status


def test_live_vehicles_mark_missing_prediction_unknown(client, db_session, monkeypatch):
    snapshot, _ = _snapshot(db_session, datetime.now(UTC), None)
    monkeypatch.setattr("app.live_vehicles._get_snapshot", lambda _now: (snapshot, None))

    response = client.get("/api/vehicles")

    vehicle = response.json()["vehicles"][0]
    assert vehicle["delay_seconds"] is None
    assert vehicle["status"] == "unknown"


def test_live_vehicles_discard_stale_position(client, db_session, monkeypatch):
    now = datetime.now(UTC)
    snapshot, _ = _snapshot(db_session, now - timedelta(minutes=3), 0)
    snapshot = VehicleSnapshot(
        now,
        snapshot.positions,
        snapshot.estimates,
        estimates_header_time=now,
    )
    monkeypatch.setattr("app.live_vehicles._get_snapshot", lambda _now: (snapshot, None))

    response = client.get("/api/vehicles")

    assert response.status_code == 200
    assert response.json()["vehicles"] == []
    assert "Nu sunt vehicule" in response.json()["message"]


def test_live_vehicles_ignore_stale_trip_updates(client, db_session, monkeypatch):
    now = datetime.now(UTC)
    snapshot, _ = _snapshot(db_session, now, 420)
    snapshot = VehicleSnapshot(
        snapshot.header_time,
        snapshot.positions,
        snapshot.estimates,
        estimates_header_time=now - timedelta(minutes=3),
    )
    monkeypatch.setattr("app.live_vehicles._get_snapshot", lambda _now: (snapshot, None))

    response = client.get("/api/vehicles")

    vehicle = response.json()["vehicles"][0]
    assert vehicle["delay_seconds"] is None
    assert vehicle["status"] == "unknown"
    assert "Estimările întârzierii nu sunt disponibile" in response.json()["message"]
