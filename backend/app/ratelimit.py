"""Limit of API requests per IP address (US-16).

Counted in memory: the API runs as a single process, and losing the counts at a
restart does no harm.

The address is the one the server reports (`scope["client"]`). Behind a proxy,
uvicorn takes it from X-Forwarded-For only if FORWARDED_ALLOW_IPS trusts the
proxy; the header is never read here, because any client can send it.
"""

import math
import time
from collections.abc import Callable
from dataclasses import dataclass
from ipaddress import IPv6Address, ip_address, ip_network

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.config import settings

WINDOW_SECONDS = 60
# Docker asks for it every 15 s; refusing it would mark the backend unhealthy.
EXEMPT_PATHS = {"/api/health"}


@dataclass
class _Window:
    ends_at: float
    requests: int = 0


class RateLimiter:
    """At most `limit` requests per client in a minute, which starts at the
    client's first request."""

    def __init__(self, limit: int, clock: Callable[[], float] = time.monotonic):
        self.limit = limit
        self._clock = clock
        self.reset()

    def __len__(self) -> int:
        """Clients remembered."""
        return len(self._windows)

    def reset(self) -> None:
        self._windows: dict[str, _Window] = {}
        self._next_cleanup = self._clock() + WINDOW_SECONDS

    def hit(self, address: str) -> int | None:
        """Count a request. None: allowed; otherwise the seconds to wait."""
        now = self._clock()
        if now >= self._next_cleanup:
            self._windows = {key: w for key, w in self._windows.items() if w.ends_at > now}
            self._next_cleanup = now + WINDOW_SECONDS

        key = client_key(address)
        window = self._windows.get(key)
        if window is None or window.ends_at <= now:
            window = self._windows[key] = _Window(ends_at=now + WINDOW_SECONDS)
        if window.requests >= self.limit:
            return math.ceil(window.ends_at - now)
        window.requests += 1
        return None


def client_key(address: str) -> str:
    """The address, or its /64 network for IPv6: a home connection gets a whole
    /64 and can change address inside it at will."""
    try:
        ip = ip_address(address)
    except ValueError:
        return address
    if isinstance(ip, IPv6Address):
        if ip.ipv4_mapped:  # ::ffff:203.0.113.7, an IPv4 client on an IPv6 socket
            return str(ip.ipv4_mapped)
        return str(ip_network((int(ip), 64), strict=False))
    return str(ip)


limiter = RateLimiter(settings.rate_limit_per_minute)


class RateLimitMiddleware:
    """Answers 429 with Retry-After once a client is over the limit."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] not in EXEMPT_PATHS:
            client = scope.get("client")
            wait = limiter.hit(client[0] if client else "unknown")
            if wait is not None:
                response = JSONResponse(
                    {"detail": f"Prea multe cereri. Încercați din nou peste {wait} s."},
                    status_code=429,
                    headers={"Retry-After": str(wait)},
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)
