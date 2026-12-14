from fastapi import Depends, FastAPI

from app.db import database_ok
from app.routers.auth import router as auth_router
from app.routers.coverage import router as coverage_router
from app.routers.export import router as export_router
from app.routers.lines import router as lines_router
from app.routers.rankings import router as rankings_router
from app.routers.search import router as search_router
from app.routers.stations import router as stations_router
from app.routers.stops import router as stops_router

app = FastAPI(title="Monitorizare întârzieri STB", version="0.1.0")
app.include_router(search_router)
app.include_router(auth_router)
app.include_router(lines_router)
app.include_router(stops_router)
app.include_router(stations_router)
app.include_router(export_router)
app.include_router(coverage_router)
app.include_router(rankings_router)


def get_database_check():
    return database_ok


@app.get("/api/health")
def health(check=Depends(get_database_check)) -> dict[str, str]:
    """Liveness of the API and its database (starting point for NFR-09)."""
    return {"status": "ok", "database": "ok" if check() else "unavailable"}
