"""US-02b: fill skipped stops from Trip Updates estimates (issue #25).

Acceptance criteria:
  AC1  Stops skipped between two consecutive position observations of the same
       trip receive the time from the latest Trip Updates estimate for that
       stop, with method trip_update_estimate.
  AC2  An estimate never replaces a position arrival for the same
       (service date, trip, stop sequence).
  AC3  Without an estimate for a skipped stop, no arrival is created for it.
  AC4  Reprocessing the same period gives the same arrivals.
  AC5  The time is kept between the two observations around the skipped stop:
       the vehicle cannot have been there before the first or after the second.
  AC6  A stop the vehicle was heading to before it went unseen for more than
       60 s is timed the same way: the next position can come many minutes
       after the stop.
"""

from datetime import UTC, date, datetime, timedelta

from app.arrivals.detector import (
    ArrivalDetector,
    ArrivalMethod,
    StopEstimate,
    VehicleObservation,
    VehicleStatus,
)

T0 = datetime(2026, 12, 10, 7, 0, 0, tzinfo=UTC)
DAY = date(2026, 12, 10)
STOPPED = VehicleStatus.STOPPED_AT
IN_TRANSIT = VehicleStatus.IN_TRANSIT_TO
ESTIMATE = ArrivalMethod.TRIP_UPDATE_ESTIMATE


def at(seconds: int) -> datetime:
    return T0 + timedelta(seconds=seconds)


def obs(seq: int, time: datetime, status: VehicleStatus = IN_TRANSIT, trip: str = "T41") -> VehicleObservation:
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


def est(seq: int, time: datetime, trip: str = "T41", day: date = DAY) -> StopEstimate:
    return StopEstimate(service_date=day, trip_id=trip, stop_id=f"S{seq}", stop_sequence=seq, arrival_at=time)


def skip(estimates: list[StopEstimate], first: int = 34, last: int = 37):
    """The vehicle heads to stop `first` at 0 s and is next seen heading to
    stop `last` at 60 s; `estimates` are known by then."""
    detector = ArrivalDetector()
    arrivals = detector.process(at(0), [obs(first, at(0))])
    detector.add_estimates(estimates)
    return arrivals + detector.process(at(60), [obs(last, at(60))])


def estimated(arrivals) -> list[tuple[int, datetime]]:
    return [(a.stop_sequence, a.observed_at) for a in arrivals if a.method is ESTIMATE]


# --- AC1: skipped stops get the latest estimate -----------------------------------


def test_skipped_stops_get_the_estimated_time():
    arrivals = skip([est(35, at(20)), est(36, at(40))])

    # in stop order, after the stop the vehicle was heading to
    assert [(a.stop_sequence, a.method) for a in arrivals] == [
        (34, ArrivalMethod.SEQUENCE_ADVANCE),
        (35, ESTIMATE),
        (36, ESTIMATE),
    ]
    assert estimated(arrivals) == [(35, at(20)), (36, at(40))]


def test_an_estimated_arrival_has_every_field():
    arrival = skip([est(35, at(20))])[-1]

    assert (arrival.service_date, arrival.trip_id, arrival.route_id) == (DAY, "T41", "41")
    assert (arrival.stop_id, arrival.stop_sequence) == ("S35", 35)
    assert arrival.vehicle_id == "V1"


def test_the_latest_estimate_is_used():
    detector = ArrivalDetector()
    detector.process(at(0), [obs(34, at(0))])
    detector.add_estimates([est(35, at(10))])
    detector.add_estimates([est(35, at(25))])

    assert estimated(detector.process(at(60), [obs(36, at(60))])) == [(35, at(25))]


def test_an_estimate_missing_from_later_updates_is_still_used():
    # Trip Updates stop listing a stop once the vehicle is considered past it
    detector = ArrivalDetector()
    detector.process(at(0), [obs(34, at(0))])
    detector.add_estimates([est(35, at(20)), est(36, at(40))])
    detector.add_estimates([est(36, at(45))])

    assert estimated(detector.process(at(60), [obs(37, at(60))])) == [(35, at(20)), (36, at(45))]


def test_no_stop_skipped_means_no_estimated_arrival():
    assert estimated(skip([est(34, at(5)), est(35, at(20)), est(36, at(40))], first=34, last=35)) == []


def test_estimates_belong_to_one_trip_and_service_day():
    other_trip = est(35, at(20), trip="T112")
    other_day = est(35, at(20), day=DAY - timedelta(days=1))

    assert estimated(skip([other_trip, other_day])) == []


# --- AC2: position arrivals win ---------------------------------------------------


def test_an_estimate_does_not_replace_a_position_arrival():
    detector = ArrivalDetector()
    detector.add_estimates([est(34, at(5)), est(35, at(20)), est(36, at(40))])
    arrivals = detector.process(at(0), [obs(34, at(0), STOPPED)])
    arrivals += detector.process(at(60), [obs(36, at(60), STOPPED)])

    assert [(a.stop_sequence, a.method, a.observed_at) for a in arrivals] == [
        (34, ArrivalMethod.STOPPED_AT, at(0)),
        (35, ESTIMATE, at(20)),
        (36, ArrivalMethod.STOPPED_AT, at(60)),
    ]


# --- AC3: no estimate, no arrival -------------------------------------------------


def test_a_skipped_stop_without_an_estimate_is_left_out():
    assert estimated(skip([est(36, at(40))])) == [(36, at(40))]


# --- AC4: reprocessing is deterministic --------------------------------------------


def test_reprocessing_gives_the_same_arrivals():
    estimates = [est(35, at(20)), est(36, at(40))]

    assert skip(estimates) == skip(estimates)


# --- AC5: the time stays between the two observations -------------------------------


def test_an_estimate_after_the_vehicle_was_seen_past_the_stop_is_limited():
    # the usual case on real data: the vehicle moved faster than predicted
    assert estimated(skip([est(35, at(20)), est(36, at(180))])) == [(35, at(20)), (36, at(60))]


def test_an_estimate_before_the_vehicle_was_seen_heading_there_is_limited():
    assert estimated(skip([est(35, at(-90)), est(36, at(40))])) == [(35, at(0)), (36, at(40))]


# --- stale positions -----------------------------------------------------------------


def test_a_stale_position_does_not_skip_stops():
    detector = ArrivalDetector(max_age=timedelta(minutes=2))
    detector.process(at(0), [obs(34, at(0))])
    detector.add_estimates([est(35, at(20))])

    assert detector.process(at(600), [obs(36, at(60))]) == []


# --- AC6: the stop before a long time without positions --------------------------------


def unseen(seconds: int, estimates: list[StopEstimate], status: VehicleStatus = IN_TRANSIT, next_stop: int = 35):
    """The vehicle is at / heading to stop 34 at 0 s, then not seen for `seconds`."""
    detector = ArrivalDetector()
    arrivals = detector.process(at(0), [obs(34, at(0), status)])
    detector.add_estimates(estimates)
    return arrivals + detector.process(at(seconds), [obs(next_stop, at(seconds))])


def summary(arrivals) -> list[tuple[int, ArrivalMethod, datetime]]:
    return [(a.stop_sequence, a.method, a.observed_at) for a in arrivals]


def test_the_stop_before_a_long_gap_gets_the_estimated_time():
    # without the estimate it would be recorded 30 minutes late
    arrivals = unseen(1800, [est(34, at(45))])

    assert summary(arrivals) == [(34, ESTIMATE, at(45))]
    assert arrivals[0].stop_id == "S34"


def test_after_a_long_gap_the_estimate_is_limited_too():
    assert summary(unseen(300, [est(34, at(900))])) == [(34, ESTIMATE, at(300))]
    assert summary(unseen(300, [est(34, at(-90))])) == [(34, ESTIMATE, at(0))]


def test_after_a_long_gap_times_do_not_go_back_between_stops():
    arrivals = unseen(600, [est(34, at(45)), est(35, at(120)), est(36, at(200))], next_stop=37)

    assert summary(arrivals) == [
        (34, ESTIMATE, at(45)),
        (35, ESTIMATE, at(120)),
        (36, ESTIMATE, at(200)),
    ]


def test_up_to_60_seconds_the_next_position_is_used():
    advance = ArrivalMethod.SEQUENCE_ADVANCE

    assert summary(unseen(60, [est(34, at(20))])) == [(34, advance, at(60))]
    assert summary(unseen(61, [est(34, at(20))])) == [(34, ESTIMATE, at(20))]


def test_after_a_long_gap_without_an_estimate_the_next_position_is_used():
    assert summary(unseen(300, [])) == [(34, ArrivalMethod.SEQUENCE_ADVANCE, at(300))]


def test_a_stop_already_seen_is_not_changed_by_a_long_gap():
    assert summary(unseen(300, [est(34, at(45))], status=STOPPED)) == [(34, ArrivalMethod.STOPPED_AT, at(0))]
