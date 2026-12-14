"""US-02b: reading archived Trip Updates snapshots (issue #25)."""

import gzip
from datetime import UTC, date, datetime

from google.transit import gtfs_realtime_pb2

from app.arrivals.detector import StopEstimate
from app.arrivals.feed import parse_trip_updates, read_trip_updates

ARRIVAL = datetime(2026, 12, 10, 7, 2, 7, tzinfo=UTC)


def make_message(trip_id: str = "TRIP_LV_124_1_18", start_date: str = "20261210"):
    """A message with one trip and no stops, shaped like the TPBI feed."""
    message = gtfs_realtime_pb2.FeedMessage()
    message.header.gtfs_realtime_version = "1.0"
    message.header.timestamp = int(ARRIVAL.timestamp())
    update = message.entity.add(id="e1").trip_update
    update.trip.trip_id = trip_id
    update.trip.start_date = start_date
    update.trip.route_id = "124"
    return message, update


def add_stop(update, sequence: int = 10, stop_id: str = "7543"):
    stop = update.stop_time_update.add(stop_sequence=sequence, stop_id=stop_id)
    stop.arrival.time = int(ARRIVAL.timestamp())
    return stop


def test_reads_the_estimated_arrival_of_each_stop():
    message, update = make_message()
    add_stop(update, 10, "7543")
    add_stop(update, 11, "5978")

    assert parse_trip_updates(message.SerializeToString()) == [
        StopEstimate(date(2026, 12, 10), "TRIP_LV_124_1_18", "7543", 10, ARRIVAL),
        StopEstimate(date(2026, 12, 10), "TRIP_LV_124_1_18", "5978", 11, ARRIVAL),
    ]


def test_a_stop_with_only_a_departure_is_skipped():
    # the first stop of a trip in the real feed
    message, update = make_message()
    first = update.stop_time_update.add(stop_sequence=1, stop_id="12220")
    first.departure.time = int(ARRIVAL.timestamp())
    add_stop(update, 2)

    assert [e.stop_sequence for e in parse_trip_updates(message.SerializeToString())] == [2]


def test_a_stop_without_a_sequence_is_skipped():
    message, update = make_message()
    add_stop(update).ClearField("stop_sequence")

    assert parse_trip_updates(message.SerializeToString()) == []


def test_a_stop_the_vehicle_will_not_serve_is_skipped():
    message, update = make_message()
    add_stop(update).schedule_relationship = gtfs_realtime_pb2.TripUpdate.StopTimeUpdate.SKIPPED

    assert parse_trip_updates(message.SerializeToString()) == []


def test_a_trip_without_id_or_start_date_is_skipped():
    for incomplete in ({"trip_id": ""}, {"start_date": ""}):
        message, update = make_message(**incomplete)
        add_stop(update)

        assert parse_trip_updates(message.SerializeToString()) == []


def test_entities_of_other_kinds_are_skipped():
    message, update = make_message()
    add_stop(update)
    message.entity.add(id="v1").vehicle.trip.trip_id = "T41"

    assert len(parse_trip_updates(message.SerializeToString())) == 1


def test_reads_a_compressed_snapshot_file(tmp_path):
    message, update = make_message()
    add_stop(update)
    path = tmp_path / "20261210T070003Z.pb.gz"
    path.write_bytes(gzip.compress(message.SerializeToString()))

    assert [e.stop_sequence for e in read_trip_updates(path)] == [10]
