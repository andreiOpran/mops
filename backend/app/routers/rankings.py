"""The most delayed lines and stations over a range of service days (US-13, FR-12)."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Arrival, ProcessedDay
from app.routers.search import route_ends
from app.routers.stops import _latest_routes
from app.schemas.lines import NO_DATA_MESSAGE
from app.schemas.rankings import TOO_FEW_MESSAGE, RankedLine, RankedStation, Rankings
from app.stations import station_of
from app.stats import MAX_NETWORK_DAYS, date_range
from app.transit import ON_TIME_MAX_SECONDS, ON_TIME_MIN_SECONDS, vehicle_type

router = APIRouter(prefix="/api/rankings", tags=["rankings"])

DEFAULT_LIMIT = 10
MAX_LIMIT = 5000  # more than the lines and the stations of the network
# One trip of a tram line already gives about 30 arrivals, all late together:
# the minimum has to be more than a few trips.
DEFAULT_MIN_OBSERVATIONS = 100


@dataclass
class Totals:
    """Sums that can be added up: a line over its stops, a station over its platforms."""

    observations: int = 0
    delay_seconds: int = 0
    on_time: int = 0

    def add(self, observations: int, delay_seconds: int, on_time: int) -> None:
        self.observations += observations
        self.delay_seconds += delay_seconds
        self.on_time += on_time

    @property
    def mean(self) -> float:
        return self.delay_seconds / self.observations

    def fields(self) -> dict:
        return {
            "observation_count": self.observations,
            "mean_delay_seconds": self.mean,
            "on_time_pct": 100 * self.on_time / self.observations,
        }


@dataclass
class Ranked:
    """Every ranked line and station, with its id, highest mean delay first."""

    lines: list[tuple[str, Totals]]
    stations: list[tuple[str, Totals]]
    has_arrivals: bool


class KeptRankings:
    """The rankings already computed, until the daily job processes another day.

    They read every arrival of the network, which takes seconds. Kept in memory:
    the API runs as a single process.
    """

    MAX_ENTRIES = 200  # anyone can ask for any interval

    def __init__(self) -> None:
        self._data = None
        self._entries: dict[tuple, Ranked] = {}

    def get(self, data: datetime, key: tuple) -> Ranked | None:
        return self._entries.get(key) if data == self._data else None

    def put(self, data: datetime, key: tuple, value: Ranked) -> None:
        if data != self._data or len(self._entries) >= self.MAX_ENTRIES:
            self._entries = {}
            self._data = data
        self._entries[key] = value


_kept = KeptRankings()


@router.get("")
def rankings(
    date_from: date | None = Query(None, description="First service day (default: 6 days before date_to)"),
    date_to: date | None = Query(None, description="Last service day, included (default: today)"),
    min_observations: int = Query(
        DEFAULT_MIN_OBSERVATIONS, ge=1, description="Lines and stations with fewer arrivals are left out"
    ),
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT, description="How many lines and how many stations"),
    session: Session = Depends(get_session),
) -> Rankings:
    """The most delayed lines and stations of the network, highest mean delay first."""
    date_from, date_to = date_range(date_from, date_to)
    if (date_to - date_from).days + 1 > MAX_NETWORK_DAYS:
        raise HTTPException(422, f"Intervalul poate avea cel mult {MAX_NETWORK_DAYS} de zile.")

    ranked = _ranked(session, date_from, date_to, min_observations)
    top_lines = ranked.lines[:limit]
    top_stations = ranked.stations[:limit]

    routes = _latest_routes(session, {route_id for route_id, _ in top_lines})
    termini = route_ends(session, routes.values())
    lines = []
    for route_id, totals in top_lines:
        route = routes.get(route_id)
        lines.append(
            RankedLine(
                route_id=route_id,
                short_name=route.short_name if route else route_id,
                vehicle_type=vehicle_type(route.route_type) if route else "other",
                color=route.color if route else None,
                termini=termini[route.id] if route else [],
                **totals.fields(),
            )
        )
    stations = {station.station_id: station for station in station_of(session).values()}

    message = None
    if not top_lines and not top_stations:
        message = TOO_FEW_MESSAGE if ranked.has_arrivals else NO_DATA_MESSAGE
    return Rankings(
        date_from=date_from,
        date_to=date_to,
        min_observations=min_observations,
        lines=lines,
        stations=[
            RankedStation(
                station_id=station_id,
                name=stations[station_id].name,
                description=stations[station_id].description,
                **totals.fields(),
            )
            for station_id, totals in top_stations
        ],
        line_count=len(ranked.lines),
        station_count=len(ranked.stations),
        message=message,
    )


def _ranked(session: Session, date_from: date, date_to: date, min_observations: int) -> Ranked:
    # Nothing to compare with on a developer's computer, where no day is processed.
    data = session.scalar(select(func.max(ProcessedDay.processed_at)))
    key = (date_from, date_to, min_observations)
    if data is not None and (kept := _kept.get(data, key)):
        return kept
    by_line, by_station = _totals(session, date_from, date_to)
    ranked = Ranked(_sorted(by_line, min_observations), _sorted(by_station, min_observations), bool(by_line))
    if data is not None:
        _kept.put(data, key, ranked)
    return ranked


def _totals(session: Session, date_from: date, date_to: date) -> tuple[dict[str, Totals], dict[str, Totals]]:
    """Totals per route_id and per station_id, from a single read of the arrivals.

    Platforms that are not in the newest schedule belong to no station.
    """
    delay = Arrival.delay_seconds
    rows = session.execute(
        select(
            Arrival.route_id,
            Arrival.stop_id,
            func.count(),
            func.sum(delay),
            func.count().filter(delay.between(ON_TIME_MIN_SECONDS, ON_TIME_MAX_SECONDS)),
        )
        # Detected but not yet matched to the timetable: no delay to count.
        .where(Arrival.service_date.between(date_from, date_to), delay.is_not(None))
        .group_by(Arrival.route_id, Arrival.stop_id)
    )
    stations = station_of(session)
    by_line: dict[str, Totals] = defaultdict(Totals)
    by_station: dict[str, Totals] = defaultdict(Totals)
    for route_id, stop_id, *sums in rows:
        by_line[route_id].add(*sums)
        if stop_id in stations:
            by_station[stations[stop_id].station_id].add(*sums)
    return by_line, by_station


def _sorted(totals: dict[str, Totals], min_observations: int) -> list[tuple[str, Totals]]:
    """Highest mean delay first; on a tie, more observations, then the id."""
    enough = [(key, t) for key, t in totals.items() if t.observations >= min_observations]
    enough.sort(key=lambda item: (-item[1].mean, -item[1].observations, item[0]))
    return enough
