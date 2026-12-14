"""Reading archived Vehicle Positions and Trip Updates snapshots (*.pb.gz saved by the collector, T-01)."""

import gzip
from datetime import UTC, date, datetime
from functools import lru_cache
from pathlib import Path

from google.transit import gtfs_realtime_pb2

from app.arrivals.detector import StopEstimate, VehicleObservation, VehicleStatus


@lru_cache(maxsize=16)
def _service_date(start_date: str) -> date:
    """Cached: strptime is slow, and a snapshot repeats the same one or two days."""
    return datetime.strptime(start_date, "%Y%m%d").date()


def parse_vehicle_positions(data: bytes) -> tuple[datetime, list[VehicleObservation]]:
    """Decode one GTFS-RT Vehicle Positions message.

    Returns (feed header time, observations). Vehicles without a trip,
    start date or stop sequence are skipped: they can't produce an arrival.
    """
    message = gtfs_realtime_pb2.FeedMessage()
    message.ParseFromString(data)
    header_time = datetime.fromtimestamp(message.header.timestamp, UTC)

    observations = []
    for entity in message.entity:
        if not entity.HasField("vehicle"):
            continue
        vehicle = entity.vehicle
        if not (vehicle.trip.trip_id and vehicle.trip.start_date and vehicle.HasField("current_stop_sequence")):
            continue
        observations.append(
            VehicleObservation(
                vehicle_id=vehicle.vehicle.id or entity.id,
                trip_id=vehicle.trip.trip_id,
                route_id=vehicle.trip.route_id,
                service_date=_service_date(vehicle.trip.start_date),
                stop_id=vehicle.stop_id,
                stop_sequence=vehicle.current_stop_sequence,
                status=VehicleStatus(vehicle.current_status),
                timestamp=datetime.fromtimestamp(vehicle.timestamp, UTC) if vehicle.timestamp else header_time,
            )
        )
    return header_time, observations


def read_snapshot(path: Path) -> tuple[datetime, list[VehicleObservation]]:
    """Read one gzip-compressed snapshot file from the collector archive."""
    return parse_vehicle_positions(gzip.decompress(Path(path).read_bytes()))


def parse_trip_updates(data: bytes) -> list[StopEstimate]:
    """Decode one GTFS-RT Trip Updates message into the estimated arrivals.

    Trips without an id or start date are skipped, and so are stops without a
    sequence or an arrival time (the first stop only has a departure) and stops
    the vehicle will not serve.
    """
    message = gtfs_realtime_pb2.FeedMessage()
    message.ParseFromString(data)
    not_served = gtfs_realtime_pb2.TripUpdate.StopTimeUpdate.SKIPPED

    estimates = []
    for entity in message.entity:
        trip = entity.trip_update.trip
        if not (trip.trip_id and trip.start_date):
            continue
        service_date = _service_date(trip.start_date)
        trip_id = trip.trip_id
        for stop in entity.trip_update.stop_time_update:
            arrival = stop.arrival.time
            if not (arrival and stop.HasField("stop_sequence")) or stop.schedule_relationship == not_served:
                continue
            estimates.append(
                StopEstimate(
                    service_date,
                    trip_id,
                    stop.stop_id,
                    stop.stop_sequence,
                    datetime.fromtimestamp(arrival, UTC),
                )
            )
    return estimates


def read_trip_updates(path: Path) -> list[StopEstimate]:
    """Read one gzip-compressed Trip Updates file from the collector archive."""
    return parse_trip_updates(gzip.decompress(Path(path).read_bytes()))
