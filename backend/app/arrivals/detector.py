"""Arrival detection from Vehicle Positions (US-02a) and Trip Updates (US-02b).

The detector is fed one Vehicle Positions snapshot at a time, in time order,
and returns the arrivals it can confirm:

- `stopped_at`: the vehicle is reported STOPPED_AT a stop;
- `sequence_advance`: the vehicle was heading to a stop and is next seen with a
  higher stop sequence, so it passed that stop between two polls;
- `trip_update_estimate`: the stop was skipped entirely between two
  observations; its time is the latest Trip Updates estimate, kept between the
  two observations. Without an estimate the stop is left out.

After a long gap between two observations (`max_gap`) the next position says
little about when the vehicle reached the stop it was heading to, so that stop
is timed by the estimate too, if there is one.
"""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from enum import Enum
from typing import NamedTuple


class VehicleStatus(Enum):
    INCOMING_AT = 0
    STOPPED_AT = 1
    IN_TRANSIT_TO = 2


class ArrivalMethod(Enum):
    STOPPED_AT = "stopped_at"
    SEQUENCE_ADVANCE = "sequence_advance"
    TRIP_UPDATE_ESTIMATE = "trip_update_estimate"


@dataclass(frozen=True)
class VehicleObservation:
    """One vehicle in one Vehicle Positions snapshot."""

    vehicle_id: str
    trip_id: str
    route_id: str
    service_date: date  # trip.start_date
    stop_id: str
    stop_sequence: int
    status: VehicleStatus
    timestamp: datetime  # when the vehicle reported this position (UTC)


class StopEstimate(NamedTuple):
    """The arrival time predicted for one stop of a trip in Trip Updates.

    A day has tens of millions of them: a NamedTuple is faster to create and
    smaller than a dataclass.
    """

    service_date: date  # trip.start_date
    trip_id: str
    stop_id: str
    stop_sequence: int
    arrival_at: datetime


@dataclass(frozen=True)
class Arrival:
    service_date: date
    trip_id: str
    route_id: str
    stop_id: str
    stop_sequence: int
    observed_at: datetime
    method: ArrivalMethod
    vehicle_id: str


class ArrivalDetector:
    def __init__(
        self, max_age: timedelta = timedelta(minutes=2), max_gap: timedelta = timedelta(seconds=60)
    ) -> None:
        self.max_age = max_age
        self.max_gap = max_gap
        # last fresh observation per trip, keyed by (service_date, trip_id)
        self._last: dict[tuple[date, str], VehicleObservation] = {}
        # arrivals already emitted: (service_date, trip_id, stop_sequence)
        self._seen: set[tuple[date, str, int]] = set()
        # latest estimate per stop, same key as _seen
        self._estimates: dict[tuple[date, str, int], StopEstimate] = {}

    def add_estimates(self, estimates: Iterable[StopEstimate]) -> None:
        """Remember the estimates of one Trip Updates snapshot. Call it in time
        order with process(): a newer estimate replaces the older one."""
        for estimate in estimates:
            key = (estimate.service_date, estimate.trip_id, estimate.stop_sequence)
            if key not in self._seen:
                self._estimates[key] = estimate

    def process(self, snapshot_time: datetime, observations: list[VehicleObservation]) -> list[Arrival]:
        """Process one snapshot and return the new arrivals it confirms."""
        arrivals: list[Arrival] = []
        for current in observations:
            if snapshot_time - current.timestamp > self.max_age:
                continue

            trip = (current.service_date, current.trip_id)
            previous = self._last.get(trip)
            if previous is not None:
                if current.stop_sequence < previous.stop_sequence:
                    continue
                if current.stop_sequence > previous.stop_sequence:
                    if current.timestamp - previous.timestamp > self.max_gap:
                        self._emit_estimate(arrivals, previous.stop_sequence, previous, current)
                    # adds nothing if the stop has just been timed by the estimate
                    self._emit(arrivals, previous, current.timestamp, ArrivalMethod.SEQUENCE_ADVANCE, current.vehicle_id)
                    for skipped in range(previous.stop_sequence + 1, current.stop_sequence):
                        self._emit_estimate(arrivals, skipped, previous, current)

            if current.status is VehicleStatus.STOPPED_AT:
                self._emit(arrivals, current, current.timestamp, ArrivalMethod.STOPPED_AT, current.vehicle_id)
            self._last[trip] = current
        return arrivals

    def _emit_estimate(
        self, arrivals: list[Arrival], sequence: int, previous: VehicleObservation, current: VehicleObservation
    ) -> None:
        """The arrival at a stop passed between two observations, from its
        latest estimate; nothing if there is none."""
        estimate = self._estimates.get((current.service_date, current.trip_id, sequence))
        if estimate is None:
            return
        # The vehicle was not there yet at `previous` and already past it at
        # `current`, whatever the estimate says.
        observed_at = min(max(estimate.arrival_at, previous.timestamp), current.timestamp)
        at_stop = replace(current, stop_id=estimate.stop_id, stop_sequence=sequence)
        self._emit(arrivals, at_stop, observed_at, ArrivalMethod.TRIP_UPDATE_ESTIMATE, current.vehicle_id)

    def _emit(
        self,
        arrivals: list[Arrival],
        at_stop: VehicleObservation,
        observed_at: datetime,
        method: ArrivalMethod,
        vehicle_id: str,
    ) -> None:
        key = (at_stop.service_date, at_stop.trip_id, at_stop.stop_sequence)
        if key in self._seen:
            return
        self._seen.add(key)
        self._estimates.pop(key, None)  # not needed any more: keeps the memory low
        arrivals.append(
            Arrival(
                service_date=at_stop.service_date,
                trip_id=at_stop.trip_id,
                route_id=at_stop.route_id,
                stop_id=at_stop.stop_id,
                stop_sequence=at_stop.stop_sequence,
                observed_at=observed_at,
                method=method,
                vehicle_id=vehicle_id,
            )
        )
