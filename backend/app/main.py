from fastapi import Depends, FastAPI

from app.config import settings
from app.db import database_ok
from app.ratelimit import RateLimitMiddleware
from app.routers.arrivals import router as arrivals_router
from app.routers.auth import router as auth_router
from app.routers.coverage import router as coverage_router
from app.routers.export import router as export_router
from app.routers.favorites import router as favorites_router
from app.routers.lines import router as lines_router
from app.routers.rankings import router as rankings_router
from app.routers.search import router as search_router
from app.routers.stations import router as stations_router
from app.routers.stops import router as stops_router
from app.routers.vehicles import router as vehicles_router
from app.stats import keep_in_browser

DESCRIPTION = f"""Delays of the buses, trams and trolleybuses in Bucharest, measured from the TPBI
real-time feeds. Read-only, no account needed.

- Days are service days (`YYYY-MM-DD`); times are ISO 8601 in Bucharest time; delays are in seconds, negative = early.
- At most {settings.rate_limit_per_minute} requests a minute per IP address. Over that the answer is `429`, and
  `Retry-After` says how many seconds to wait.
- `GET /api/arrivals` returns pages; `GET /api/export/arrivals.csv` returns everything as one file.
"""

# Under /api, the only path the web server passes to the backend.
app = FastAPI(
    title="Monitorizare întârzieri STB",
    version="0.1.0",
    description=DESCRIPTION,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
)
app.add_middleware(RateLimitMiddleware)
app.include_router(search_router)
# The accounts and favorites serve the web app only: not part of the public API.
app.include_router(auth_router, include_in_schema=False)
app.include_router(favorites_router, include_in_schema=False)
app.include_router(lines_router, dependencies=[Depends(keep_in_browser)])
app.include_router(stops_router, dependencies=[Depends(keep_in_browser)])
app.include_router(stations_router, dependencies=[Depends(keep_in_browser)])
app.include_router(export_router)
app.include_router(coverage_router, dependencies=[Depends(keep_in_browser)])
app.include_router(rankings_router, dependencies=[Depends(keep_in_browser)])
app.include_router(arrivals_router)
app.include_router(vehicles_router)


def get_database_check():
    return database_ok


@app.get("/api/health")
def health(check=Depends(get_database_check)) -> dict[str, str]:
    """Liveness of the API and its database (starting point for NFR-09)."""
    return {"status": "ok", "database": "ok" if check() else "unavailable"}
