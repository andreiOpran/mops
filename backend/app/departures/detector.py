"""When each trip leaves its first stop, from Vehicle Positions (US-17).

Fed the same snapshots as the arrival detector, in time order. A vehicle has
left a stop when it is first seen heading to the next one, or past it:

- it was seen at the stop, at most `max_gap` before;
- otherwise (many vehicles send no position while they wait, or report the new
  trip only on the way), it is seen on the way to the very next stop. Further
  along the route it left at an unknown time, and no departure is reported.

The positions do not say which stop is the first one, so the first stop a
vehicle is seen leaving is reported. Saving (store.py) keeps only those that
are first in the timetable.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from app.arrivals.detector import VehicleObservation, VehicleStatus


@dataclass(frozen=True)
class Departure:
    service_date: date
    trip_id: str
    route_id: str
    stop_sequence: int  # the stop it left
    observed_at: datetime
    vehicle_id: str


class DepartureDetector:
    def __init__(
        self, max_age: timedelta = timedelta(minutes=2), max_gap: timedelta = timedelta(seconds=60)
    ) -> None:
        self.max_age = max_age
        self.max_gap = max_gap
        # last fresh observation per trip, keyed by (service_date, trip_id)
        self._last: dict[tuple[date, str], VehicleObservation] = {}
        # trips already seen moving from one stop to another
        self._moved: set[tuple[date, str]] = set()
        self._last_snapshot: datetime | None = None

    def process(self, snapshot_time: datetime, observations: list[VehicleObservation]) -> list[Departure]:
        """Process one snapshot and return the departures it shows."""
        # After a gap in the data, or at its start, a new position may be old news.
        watched = self._last_snapshot is not None and snapshot_time - self._last_snapshot <= self.max_gap
        self._last_snapshot = snapshot_time

        departures: list[Departure] = []
        for current in observations:
            if snapshot_time - current.timestamp > self.max_age:
                continue
            trip = (current.service_date, current.trip_id)
            previous = self._last.get(trip)
            if previous is not None and current.stop_sequence < previous.stop_sequence:
                continue
            self._last[trip] = current

            left = self._stop_left(previous, current, watched)
            if left is not None:
                departures.append(
                    Departure(
                        service_date=current.service_date,
                        trip_id=current.trip_id,
                        route_id=current.route_id,
                        stop_sequence=left,
                        observed_at=current.timestamp,
                        vehicle_id=current.vehicle_id,
                    )
                )
        return departures

    def _stop_left(
        self, previous: VehicleObservation | None, current: VehicleObservation, watched: bool
    ) -> int | None:
        """The sequence of the stop the vehicle has just left, if any."""
        on_the_way = watched and current.status is not VehicleStatus.STOPPED_AT
        before = current.stop_sequence - 1
        if previous is None:
            return before if on_the_way and before >= 0 else None

        trip = (current.service_date, current.trip_id)
        if current.stop_sequence == previous.stop_sequence or trip in self._moved:
            return None
        self._moved.add(trip)
        seen_there = current.timestamp - previous.timestamp <= self.max_gap
        if seen_there or (on_the_way and previous.stop_sequence == before):
            return previous.stop_sequence
        return None
