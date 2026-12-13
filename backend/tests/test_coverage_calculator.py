"""US-09: when the collector worked and when it did not (issue #11).

Acceptance criteria:
  AC1  The share of each day in which the collection worked.
  AC2  Gaps longer than 5 minutes, with their start and end.

The source is the collector's log, polls/YYYY-MM-DD.jsonl: one line per request.
"""

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from app.coverage.calculator import Period, collection_periods, daily_uptime, gaps, successful_polls

T0 = datetime(2026, 11, 24, 8, 0, 0, tzinfo=UTC)
DAY = date(2026, 11, 24)
# 24 November in Bucharest (UTC+2)
MIDNIGHT = datetime(2026, 11, 23, 22, 0, 0, tzinfo=UTC)


def at(seconds: int) -> datetime:
    return T0 + timedelta(seconds=seconds)


def hour(hours: float) -> datetime:
    """A time of 24 November, in hours since midnight in Bucharest."""
    return MIDNIGHT + timedelta(hours=hours)


# --- reading the log ---------------------------------------------------------------


def write_log(folder: Path, name: str, polls: list[tuple[datetime, str, str]]) -> None:
    folder.mkdir(exist_ok=True)
    lines = [json.dumps({"t": t.isoformat(), "feed": feed, "outcome": outcome}) for t, feed, outcome in polls]
    (folder / name).write_text("\n".join(lines) + "\n")


def test_a_poll_is_successful_when_the_feed_answered(tmp_path):
    feed = "vehiclePositions"
    write_log(
        tmp_path,
        "2026-11-24.jsonl",
        [
            (at(0), feed, "saved"),
            (at(15), feed, "not_modified"),  # answered: the data had not changed
            (at(30), feed, "error"),
            (at(45), feed, "disk_full"),
        ],
    )

    assert successful_polls(tmp_path) == [at(0), at(15)]


def test_only_vehicle_positions_count(tmp_path):
    # the arrivals are detected from the positions
    write_log(
        tmp_path,
        "2026-11-24.jsonl",
        [(at(0), "vehiclePositions", "saved"), (at(15), "tripUpdates", "saved"), (at(30), "static", "saved")],
    )

    assert successful_polls(tmp_path) == [at(0)]


def test_the_logs_of_all_days_are_read_in_time_order(tmp_path):
    feed = "vehiclePositions"
    write_log(tmp_path, "2026-11-25.jsonl", [(at(86400), feed, "saved")])
    write_log(tmp_path, "2026-11-24.jsonl", [(at(15), feed, "saved"), (at(0), feed, "saved")])

    assert successful_polls(tmp_path) == [at(0), at(15), at(86400)]


def test_a_line_cut_short_is_ignored(tmp_path):
    # the collector may be writing it, or was stopped while writing it
    write_log(tmp_path, "2026-11-24.jsonl", [(at(0), "vehiclePositions", "saved")])
    with open(tmp_path / "2026-11-24.jsonl", "a") as log:
        log.write('{"t": "2026-11-24T08:00:15+00:00", "feed": "vehicleP')

    assert successful_polls(tmp_path) == [at(0)]


# --- periods in which the collection worked ------------------------------------------


def test_regular_polls_are_one_period():
    assert collection_periods([at(0), at(15), at(30)]) == [Period(at(0), at(30))]


def test_a_failed_poll_or_two_does_not_end_the_period():
    # up to 60 s between successful polls
    assert collection_periods([at(0), at(60), at(75)]) == [Period(at(0), at(75))]


def test_more_than_60_seconds_without_a_poll_ends_the_period():
    assert collection_periods([at(0), at(15), at(76), at(91)]) == [Period(at(0), at(15)), Period(at(76), at(91))]


def test_no_polls_no_periods():
    assert collection_periods([]) == []


# --- AC2: gaps longer than 5 minutes ---------------------------------------------------


def test_a_gap_is_the_time_between_two_periods():
    periods = [Period(at(0), at(100)), Period(at(985), at(2000))]

    assert gaps(periods) == [Period(at(100), at(985))]


def test_only_gaps_longer_than_5_minutes_are_listed():
    periods = [Period(at(0), at(100)), Period(at(400), at(500)), Period(at(801), at(900))]

    # 300 s: not listed; 301 s: listed
    assert gaps(periods) == [Period(at(500), at(801))]


# --- AC1: share of each day --------------------------------------------------------------


def test_a_whole_day_of_collection_is_100_percent():
    periods = [Period(hour(-5), hour(30))]

    assert daily_uptime(periods, DAY, DAY) == {DAY: 100.0}


def test_a_gap_lowers_the_share_of_its_day():
    periods = [Period(hour(-5), hour(6)), Period(hour(12), hour(30))]

    assert daily_uptime(periods, DAY, DAY) == {DAY: 75.0}


def test_short_gaps_count_too():
    # not listed as gaps, but the collection did not work: 2 x 144 s = 0.333% of the day
    periods = [Period(hour(-5), hour(6)), Period(hour(6.04), hour(12)), Period(hour(12.04), hour(30))]

    assert daily_uptime(periods, DAY, DAY)[DAY] == pytest.approx(100 - 100 * 0.08 / 24)


def test_a_gap_over_midnight_counts_in_both_days():
    # days are Bucharest days: midnight is at 22:00 UTC
    next_day = DAY + timedelta(days=1)
    periods = [Period(hour(-5), hour(18)), Period(hour(36), hour(60))]

    assert daily_uptime(periods, DAY, next_day) == {DAY: 75.0, next_day: 50.0}


def test_the_first_day_counts_from_midnight():
    # the collection started at 18:00: a quarter of the day was collected
    assert daily_uptime([Period(hour(18), hour(30))], DAY, DAY) == {DAY: 25.0}


def test_the_last_day_counts_up_to_the_last_poll():
    # at 12:00 the rest of the day has not happened yet
    periods = [Period(hour(-5), hour(6)), Period(hour(9), hour(12))]

    assert daily_uptime(periods, DAY, DAY) == {DAY: 75.0}


def test_days_outside_the_collection_are_unknown():
    before, after = DAY - timedelta(days=1), DAY + timedelta(days=1)

    assert daily_uptime([Period(hour(0), hour(24))], before, after) == {before: None, DAY: 100.0, after: None}


def test_the_day_the_clock_changes_has_25_hours():
    # 25 October 2026: from 24 Oct 21:00 UTC to 25 Oct 22:00 UTC
    day = date(2026, 10, 25)
    start = datetime(2026, 10, 24, 21, 0, tzinfo=UTC)
    periods = [Period(start, start + timedelta(hours=20)), Period(start + timedelta(hours=25), start + timedelta(hours=30))]

    assert daily_uptime(periods, day, day) == {day: 80.0}


def test_without_polls_every_day_is_unknown():
    assert daily_uptime([], DAY, DAY) == {DAY: None}
