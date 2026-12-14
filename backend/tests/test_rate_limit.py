"""Number of API requests per IP address and minute (US-16)."""

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.ratelimit import RateLimiter, limiter

ANA, DAN = "203.0.113.7", "198.51.100.20"


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def three(clock) -> RateLimiter:
    """At most 3 requests a minute."""
    return RateLimiter(limit=3, clock=clock)


# --- counting: hit() returns None, or the seconds to wait when over the limit ---


def test_requests_up_to_the_limit_are_allowed(three):
    assert [three.hit(ANA) for _ in range(3)] == [None, None, None]


def test_over_the_limit_the_client_waits_for_the_end_of_the_minute(three, clock):
    for _ in range(3):
        three.hit(ANA)
    clock.now += 20

    assert three.hit(ANA) == 40


def test_the_wait_is_rounded_up_to_whole_seconds(three, clock):
    for _ in range(3):
        three.hit(ANA)
    clock.now += 59.8

    assert three.hit(ANA) == 1


def test_after_a_minute_the_client_can_continue(three, clock):
    for _ in range(3):
        three.hit(ANA)
    clock.now += 60

    assert [three.hit(ANA) for _ in range(3)] == [None, None, None]
    assert three.hit(ANA) is not None


def test_refused_requests_do_not_make_the_wait_longer(three, clock):
    for _ in range(50):
        three.hit(ANA)
    clock.now += 60

    assert three.hit(ANA) is None


def test_each_address_has_its_own_limit(three):
    for _ in range(4):
        three.hit(ANA)

    assert three.hit(DAN) is None


def test_ipv6_addresses_of_one_network_count_together(three):
    # one home connection gets a whole /64 and can change address at will
    for n in range(3):
        three.hit(f"2001:db8:1:1::{n}")

    assert three.hit("2001:db8:1:1:ffff::9") is not None
    assert three.hit("2001:db8:1:2::1") is None


def test_ipv4_addresses_written_as_ipv6_stay_separate(three):
    for _ in range(4):
        three.hit(f"::ffff:{ANA}")

    assert three.hit(ANA) is not None  # the same client
    assert three.hit(f"::ffff:{DAN}") is None


def test_addresses_not_seen_for_a_minute_are_forgotten(three, clock):
    for n in range(200):
        three.hit(f"10.0.0.{n}")
    clock.now += 61

    three.hit(ANA)

    assert len(three) == 1


# --- API ---


@pytest.fixture
def limit_3(client, monkeypatch):
    """The API allowing 3 requests a minute (`client` replaces the database)."""
    limiter.reset()
    monkeypatch.setattr(limiter, "limit", 3)
    yield
    limiter.reset()


def browser(address: str) -> TestClient:
    return TestClient(app, client=(address, 50000))


def test_over_the_limit_the_api_answers_429_and_says_when_to_retry(limit_3):
    ana = browser(ANA)

    responses = [ana.get("/api/stations") for _ in range(4)]

    assert [r.status_code for r in responses] == [200, 200, 200, 429]
    assert 1 <= int(responses[3].headers["retry-after"]) <= 60
    assert responses[3].json()["detail"].startswith("Prea multe cereri.")


def test_one_client_over_the_limit_does_not_block_the_others(limit_3):
    for _ in range(4):
        browser(ANA).get("/api/stations")

    assert browser(DAN).get("/api/stations").status_code == 200


def test_all_endpoints_count_together(limit_3):
    ana = browser(ANA)
    for path in ("/api/stations", "/api/arrivals", "/api/rankings-or-any-unknown-path"):
        ana.get(path)

    assert ana.get("/api/search", params={"q": "41"}).status_code == 429


def test_a_client_cannot_pass_as_another_address(limit_3):
    # only the web server in front may say who the client is, and the server
    # running the app checks that, not the app
    ana = browser(ANA)

    codes = [ana.get("/api/stations", headers={"X-Forwarded-For": f"10.0.0.{n}"}).status_code for n in range(4)]

    assert codes[3] == 429


def test_the_health_check_is_never_refused(limit_3):
    ana = browser(ANA)

    assert {ana.get("/api/health").status_code for _ in range(10)} == {200}
    assert ana.get("/api/stations").status_code == 200  # and it does not use up the limit


def test_the_default_is_120_requests_a_minute():
    assert settings.rate_limit_per_minute == 120
    assert limiter.limit == 120
