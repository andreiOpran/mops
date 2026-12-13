"""Favorite lines and stations of the logged-in account (US-15, FR-18).

A station is named by the smallest code of its platforms, which a new timetable
can change. So a favorite keeps the code it was added with, and is read as the
station that platform belongs to now.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.auth import Login, current_login
from app.db import get_session
from app.models import Arrival, Favorite, Route
from app.routers.stops import _latest_routes, _latest_stop, _stats_or_empty
from app.schemas.favorites import FavoriteLine, Favorites, FavoritesDashboard, FavoriteStation
from app.stations import Station, station_of
from app.stats import date_range, delay_columns
from app.transit import vehicle_type

router = APIRouter(prefix="/api/favorites", tags=["favorites"])

# The dashboard calculates the statistics of every favorite at once.
MAX_FAVORITES = 50


@router.get("")
def list_favorites(login: Login = Depends(current_login), db: Session = Depends(get_session)) -> Favorites:
    return Favorites(lines=_refs(db, login, "line"), stations=_station_ids(db, login))


@router.get("/stats")
def dashboard(login: Login = Depends(current_login), db: Session = Depends(get_session)) -> FavoritesDashboard:
    """Delay statistics of every favorite over the last 7 days."""
    date_from, date_to = date_range(None, None)
    recent = [
        Arrival.service_date.between(date_from, date_to),
        # Detected but not yet matched to the timetable: no delay to count.
        Arrival.delay_seconds.is_not(None),
    ]
    stations = station_of(db)
    return FavoritesDashboard(
        date_from=date_from,
        date_to=date_to,
        lines=_lines(db, _refs(db, login, "line"), recent),
        stations=[_station(db, ref, stations.get(ref), recent) for ref in _station_ids(db, login)],
    )


@router.put("/lines/{route_id}", status_code=204)
def add_line(route_id: str, login: Login = Depends(current_login), db: Session = Depends(get_session)) -> None:
    if db.scalar(select(Route.id).where(Route.route_id == route_id).limit(1)) is None:
        raise HTTPException(404, "Linia nu există.")
    if route_id not in _refs(db, login, "line"):
        _add(db, login, "line", route_id)


@router.delete("/lines/{route_id}", status_code=204)
def remove_line(route_id: str, login: Login = Depends(current_login), db: Session = Depends(get_session)) -> None:
    _remove(db, login, "line", [route_id])


@router.put("/stations/{station_id}", status_code=204)
def add_station(station_id: str, login: Login = Depends(current_login), db: Session = Depends(get_session)) -> None:
    station = station_of(db).get(station_id)
    if station is None:
        raise HTTPException(404, "Stația nu există.")
    if station.station_id not in _station_ids(db, login):
        _add(db, login, "station", station.station_id)


@router.delete("/stations/{station_id}", status_code=204)
def remove_station(station_id: str, login: Login = Depends(current_login), db: Session = Depends(get_session)) -> None:
    station = station_of(db).get(station_id)
    # Added under the code of any of its platforms.
    _remove(db, login, "station", station.stop_ids if station else [station_id])


def _refs(db: Session, login: Login, kind: str) -> list[str]:
    """The codes as they were added, oldest first."""
    return list(
        db.scalars(
            select(Favorite.ref_id)
            .where(Favorite.user_id == login.user.id, Favorite.kind == kind)
            .order_by(Favorite.created_at, Favorite.ref_id)
        )
    )


def _station_ids(db: Session, login: Login) -> list[str]:
    """The favorite stations under their present ids, each once. One missing
    from the newest timetable keeps the code it was added with."""
    stations = station_of(db)
    refs = _refs(db, login, "station")
    return list(dict.fromkeys(stations[ref].station_id if ref in stations else ref for ref in refs))


def _add(db: Session, login: Login, kind: str, ref_id: str) -> None:
    count = db.scalar(select(func.count()).select_from(Favorite).where(Favorite.user_id == login.user.id))
    if count >= MAX_FAVORITES:
        raise HTTPException(409, f"Puteți avea cel mult {MAX_FAVORITES} de favorite.")
    # Two devices can add the same one at the same moment.
    db.execute(insert(Favorite).values(user_id=login.user.id, kind=kind, ref_id=ref_id).on_conflict_do_nothing())
    db.commit()


def _remove(db: Session, login: Login, kind: str, ref_ids: list[str]) -> None:
    db.execute(
        delete(Favorite).where(
            Favorite.user_id == login.user.id, Favorite.kind == kind, Favorite.ref_id.in_(ref_ids)
        )
    )
    db.commit()


def _lines(db: Session, route_ids: list[str], recent: list) -> list[FavoriteLine]:
    routes = _latest_routes(db, set(route_ids))
    found = []
    for route_id in route_ids:
        route = routes.get(route_id)
        stats = db.execute(select(*delay_columns()).where(Arrival.route_id == route_id, *recent)).one()
        found.append(
            FavoriteLine(
                route_id=route_id,
                short_name=route.short_name if route else route_id,
                vehicle_type=vehicle_type(route.route_type) if route else "other",
                color=route.color if route else None,
                **_stats_or_empty(stats),
            )
        )
    return found


def _station(db: Session, station_id: str, station: Station | None, recent: list) -> FavoriteStation:
    """`station` is None when the newest timetable does not have it."""
    stop_ids = station.stop_ids if station else [station_id]
    place = station or _latest_stop(db, station_id)
    stats = db.execute(select(*delay_columns()).where(Arrival.stop_id.in_(stop_ids), *recent)).one()
    return FavoriteStation(
        station_id=station_id,
        name=place.name if place else station_id,
        description=place.description if place else None,
        **_stats_or_empty(stats),
    )
