"""Line delay distribution (GET /api/lines/{route_id}/distribution), US-08.

Bins are 1 minute wide, [from, to); the edges are "< -10 min" and ">= +30 min".
"""

from datetime import date, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from tests.factories import BUCHAREST, TRAM, Schedule

FIRST_BIN = -11  # "< -10 min"
LAST_BIN = 30  # ">= +30 min"


def today() -> date:
    return datetime.now(BUCHAREST).date()


def get_distribution(client, route_id: str = "R41", **params) -> dict:
    response = client.get(f"/api/lines/{route_id}/distribution", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def bin_of(body: dict, minute: int) -> dict:
    """The bin starting at `minute` (FIRST_BIN = the "< -10 min" edge)."""
    return body["bins"][minute - FIRST_BIN]


def counts(body: dict) -> dict[int, int]:
    """Non-empty bins: minute -> count."""
    return {FIRST_BIN + i: b["count"] for i, b in enumerate(body["bins"]) if b["count"]}


@pytest.fixture
def schedule(db_session: Session) -> Schedule:
    return Schedule(db_session, "6.41.1")


@pytest.fixture
def line_41(schedule: Schedule):
    """Tram 41 with one trip per direction."""
    route = schedule.route("41", TRAM, color="BE1622")
    return schedule.trip(route, 0, "Piata Presei Libere"), schedule.trip(route, 1, "Ghencea")


def arrive(schedule: Schedule, trip, *delays: int | None, day: date | None = None) -> None:
    for delay in delays:
        schedule.arrival(trip, delay, day or today())


# --- bins ---


def test_line_and_range_are_described(client, schedule, line_41):
    arrive(schedule, line_41[0], 60)

    body = get_distribution(client)

    assert (body["route_id"], body["short_name"], body["vehicle_type"], body["color"]) == (
        "R41",
        "41",
        "tram",
        "BE1622",
    )
    assert body["date_to"] == today().isoformat()
    assert body["message"] is None


def test_every_bin_is_listed_in_order_even_empty(client, line_41):
    bins = get_distribution(client)["bins"]

    assert len(bins) == 42
    assert (bins[0]["from_seconds"], bins[0]["to_seconds"]) == (None, -600)
    assert (bins[1]["from_seconds"], bins[1]["to_seconds"]) == (-600, -540)
    assert (bins[11]["from_seconds"], bins[11]["to_seconds"]) == (0, 60)
    assert (bins[-2]["from_seconds"], bins[-2]["to_seconds"]) == (1740, 1800)
    assert (bins[-1]["from_seconds"], bins[-1]["to_seconds"]) == (1800, None)
    assert all(b["count"] == 0 and b["pct"] == 0 for b in bins)


@pytest.mark.parametrize(
    ("delay", "minute"),
    [(0, 0), (59, 0), (60, 1), (-1, -1), (-60, -1), (-61, -2), (180, 3), (239, 3), (1799, 29)],
)
def test_delay_goes_into_its_minute(client, schedule, line_41, delay, minute):
    arrive(schedule, line_41[0], delay)

    assert counts(get_distribution(client)) == {minute: 1}


@pytest.mark.parametrize(
    ("delay", "minute"),
    [(-601, FIRST_BIN), (-900, FIRST_BIN), (-600, -10), (1800, LAST_BIN), (2700, LAST_BIN)],
)
def test_tails_go_into_the_edge_bins(client, schedule, line_41, delay, minute):
    arrive(schedule, line_41[0], delay)

    assert counts(get_distribution(client)) == {minute: 1}


def test_bin_counts_and_percentages_cover_both_directions(client, schedule, line_41):
    to_presei, to_ghencea = line_41
    arrive(schedule, to_presei, 10, 20, 70)
    arrive(schedule, to_ghencea, 30)

    body = get_distribution(client)

    assert body["observation_count"] == 4
    assert bin_of(body, 0) == {"from_seconds": 0, "to_seconds": 60, "count": 3, "pct": pytest.approx(75.0)}
    assert bin_of(body, 1)["pct"] == pytest.approx(25.0)


# --- early / on time / late ---


def test_early_on_time_and_late_shares(client, schedule, line_41):
    # early: -300, -120; on time: -60, 0, 100, 180; late: 181, 600
    arrive(schedule, line_41[0], -300, -120, -60, 0, 100, 180, 181, 600)

    body = get_distribution(client)

    assert body["early_pct"] == pytest.approx(25.0)
    assert body["on_time_pct"] == pytest.approx(50.0)
    assert body["late_pct"] == pytest.approx(25.0)


@pytest.mark.parametrize(
    ("delay", "category"),
    [(-61, "early_pct"), (-60, "on_time_pct"), (180, "on_time_pct"), (181, "late_pct")],
)
def test_on_time_limits_are_included(client, schedule, line_41, delay, category):
    arrive(schedule, line_41[0], delay)

    body = get_distribution(client)

    assert body[category] == pytest.approx(100.0)
    assert body["early_pct"] + body["on_time_pct"] + body["late_pct"] == pytest.approx(100.0)


def test_shares_add_up_to_100(client, schedule, line_41):
    arrive(schedule, line_41[0], -100, 0, 0, 500, 500, 500, 30)

    body = get_distribution(client)

    assert body["early_pct"] + body["on_time_pct"] + body["late_pct"] == pytest.approx(100.0)
    assert sum(b["pct"] for b in body["bins"]) == pytest.approx(100.0)


# --- what is counted ---


def test_range_filters_by_service_date(client, schedule, line_41):
    arrive(schedule, line_41[0], 10, day=today() - timedelta(days=6))
    arrive(schedule, line_41[0], 999, day=today() - timedelta(days=7))

    body = get_distribution(client)

    assert body["observation_count"] == 1
    assert counts(body) == {0: 1}


def test_other_lines_and_arrivals_without_a_delay_are_not_counted(client, schedule, line_41):
    other = schedule.trip(schedule.route("410"), 0, "Bucur Obor")
    arrive(schedule, line_41[0], 10, None)
    arrive(schedule, other, 999)

    assert get_distribution(client)["observation_count"] == 1


def test_no_data_gives_a_message_and_no_shares(client, line_41):
    body = get_distribution(client)

    assert body["observation_count"] == 0
    assert (body["early_pct"], body["on_time_pct"], body["late_pct"]) == (None, None, None)
    assert body["message"] == "Nu există date pentru intervalul selectat."


def test_date_from_after_date_to_is_rejected(client, line_41):
    response = client.get(
        "/api/lines/R41/distribution", params={"date_from": "2026-12-13", "date_to": "2026-12-07"}
    )

    assert response.status_code == 422


def test_unknown_line_is_not_found(client, line_41):
    assert client.get("/api/lines/NOPE/distribution").status_code == 404
