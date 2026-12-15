"""US-17: when each trip leaves its first stop (issue #32).

Acceptance criteria:
  AC1  The departure is the moment the vehicle is first seen heading to the
       next stop (or past it).
  AC4  Reprocessing the same snapshots gives the same departures.

The positions do not say which stop is the first one of a trip, so the detector
reports the first stop it sees the vehicle leave; saving keeps only those that
are the first stop in the timetable (test_departure_store.py).
"""

from datetime import UTC, date, datetime, timedelta

from app.arrivals.detector import VehicleObservation, VehicleStatus
from app.departures.detector import Departure, DepartureDetector

T0 = datetime(2026, 11, 16, 12, 0, 0, tzinfo=UTC)
DAY = date(2026, 11, 16)
STOPPED = VehicleStatus.STOPPED_AT
IN_TRANSIT = VehicleStatus.IN_TRANSIT_TO


def at(poll: int) -> datetime:
    """Time of the n-th poll (every 15 s)."""
    return T0 + timedelta(seconds=15 * poll)


def obs(seq: int, status: VehicleStatus, time: datetime, trip: str = "T41") -> VehicleObservation:
    return VehicleObservation(
        vehicle_id="V1",
        trip_id=trip,
        route_id="41",
        service_date=DAY,
        stop_id=f"S{seq}",
        stop_sequence=seq,
        status=status,
        timestamp=time,
    )


def run(polls: dict[int, list[VehicleObservation]]) -> list[Departure]:
    """Feed one snapshot per poll, from poll 0 to the last one; those not named are empty."""
    detector = DepartureDetector()
    departures = []
    for poll in range(max(polls) + 1):
        departures += detector.process(at(poll), polls.get(poll, []))
    return departures


def left(departures: list[Departure]) -> list[tuple[int, datetime]]:
    return [(d.stop_sequence, d.observed_at) for d in departures]


# --- AC1: seen at the stop, then past it --------------------------------------------


def test_the_vehicle_leaves_when_it_is_first_seen_heading_to_the_next_stop():
    departures = run(
        {
            0: [obs(0, STOPPED, at(0))],
            1: [obs(0, STOPPED, at(1))],
            2: [obs(1, IN_TRANSIT, at(2) - timedelta(seconds=3))],
            3: [obs(1, IN_TRANSIT, at(3))],
        }
    )

    assert departures == [
        Departure(
            service_date=DAY,
            trip_id="T41",
            route_id="41",
            stop_sequence=0,
            # the vehicle's own timestamp, not the poll time
            observed_at=at(2) - timedelta(seconds=3),
            vehicle_id="V1",
        )
    ]


def test_waiting_at_the_terminus_is_not_a_departure():
    assert run({0: [obs(0, STOPPED, at(0))], 1: [obs(0, STOPPED, at(1))]}) == []


def test_a_vehicle_seen_next_at_a_later_stop_has_left_by_then():
    departures = run({0: [obs(0, STOPPED, at(0))], 2: [obs(2, STOPPED, at(2))]})

    assert left(departures) == [(0, at(2))]


def test_the_next_stops_of_the_trip_are_not_departures():
    departures = run({poll: [obs(poll, IN_TRANSIT, at(poll))] for poll in range(5)})

    assert left(departures) == [(0, at(1))]


def test_each_trip_has_its_own_departure():
    departures = run(
        {
            0: [obs(0, STOPPED, at(0), trip="A"), obs(0, STOPPED, at(0), trip="B")],
            1: [obs(1, IN_TRANSIT, at(1), trip="A"), obs(0, STOPPED, at(1), trip="B")],
            2: [obs(1, IN_TRANSIT, at(2), trip="A"), obs(1, IN_TRANSIT, at(2), trip="B")],
        }
    )

    assert [(d.trip_id, d.observed_at) for d in departures] == [("A", at(1)), ("B", at(2))]


def test_a_sequence_going_back_does_not_undo_the_departure():
    departures = run(
        {
            0: [obs(0, STOPPED, at(0))],
            1: [obs(1, IN_TRANSIT, at(1))],
            2: [obs(0, STOPPED, at(2))],
            3: [obs(1, IN_TRANSIT, at(3))],
        }
    )

    assert left(departures) == [(0, at(1))]


# --- AC1: many vehicles report the new trip only once they have left -----------------


def test_a_trip_first_seen_heading_to_a_stop_has_just_left_the_one_before():
    departures = run({4: [obs(1, IN_TRANSIT, at(4))], 5: [obs(1, IN_TRANSIT, at(5))]})

    assert left(departures) == [(0, at(4))]


def test_a_trip_first_seen_at_its_second_stop_left_at_an_unknown_time():
    assert run({4: [obs(1, STOPPED, at(4))]}) == []


def test_a_trip_already_under_way_in_the_first_snapshot_left_at_an_unknown_time():
    # e.g. at 00:00 UTC, where the archive of a day starts
    assert run({0: [obs(1, IN_TRANSIT, at(0))], 1: [obs(1, IN_TRANSIT, at(1))]}) == []


def test_a_trip_first_seen_after_a_gap_in_the_data_left_at_an_unknown_time():
    detector = DepartureDetector()
    detector.process(at(0), [])

    # no snapshot for 10 minutes
    assert detector.process(at(40), [obs(1, IN_TRANSIT, at(40))]) == []


def test_the_first_stop_may_have_sequence_1():
    # heading to stop 1 looks like leaving a stop 0; the timetable decides
    departures = run({1: [obs(1, IN_TRANSIT, at(1))], 2: [obs(2, IN_TRANSIT, at(2))]})

    assert left(departures) == [(0, at(1)), (1, at(2))]


# --- AC1: after a long time without positions ------------------------------------------


def test_a_vehicle_silent_at_the_terminus_leaves_when_it_is_seen_heading_to_the_next_stop():
    departures = run({0: [obs(0, STOPPED, at(0))], 80: [obs(1, IN_TRANSIT, at(80))]})

    assert left(departures) == [(0, at(80))]


def test_a_vehicle_silent_until_further_along_the_route_left_at_an_unknown_time():
    assert run({0: [obs(0, STOPPED, at(0))], 80: [obs(5, IN_TRANSIT, at(80))]}) == []
    assert run({0: [obs(0, STOPPED, at(0))], 80: [obs(1, STOPPED, at(80))]}) == []


def test_old_positions_are_ignored():
    old = obs(1, IN_TRANSIT, at(1) - timedelta(minutes=3))

    assert run({0: [obs(0, STOPPED, at(0))], 1: [old]}) == []


# --- AC4 ---------------------------------------------------------------------------------


def test_reprocessing_gives_the_same_departures():
    polls = {
        0: [obs(0, STOPPED, at(0), trip="A")],
        1: [obs(1, IN_TRANSIT, at(1), trip="A"), obs(1, IN_TRANSIT, at(1), trip="B")],
        2: [obs(2, IN_TRANSIT, at(2), trip="A")],
    }

    assert len(run(polls)) == 2
    assert run(polls) == run(polls)
