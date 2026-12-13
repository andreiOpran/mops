"""Stations: the platforms of one place grouped together.

The timetable lists every platform as its own stop (7 x "Piata Unirii", one per
street). For travellers, platforms with the same name (ignoring case and
diacritics) that stand close together are one station. Decision 19 in
docs/model-date.md.
"""

import math
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass

from sqlalchemy import func, literal, select
from sqlalchemy.orm import Session

from app.models import FeedVersion, Route, Stop, StopTime, Trip
from app.transit import METRO

# Two platforms of the same name this close are linked...
LINK_METERS = 400
# ...unless the station would grow wider than this: stops along a long street
# ("Calea Mosilor") share a name too, but must not chain into one station.
MAX_DIAMETER_METERS = 550


def served_by_surface_transport():
    """At least one bus / tram / trolleybus trip stops here.

    A correlated LIMIT 1 instead of EXISTS: with EXISTS, PostgreSQL hash-joins
    all of stop_times (~0.9 s) for short queries such as "a".
    """
    return (
        select(literal(True))
        .select_from(StopTime)
        .join(Trip, Trip.id == StopTime.trip_pk)
        .join(Route, Route.id == Trip.route_pk)
        .where(StopTime.stop_pk == Stop.id, Route.route_type != METRO)
        .limit(1)
        .correlate(Stop)
        .scalar_subquery()
        .is_(True)
    )


@dataclass(frozen=True)
class Platform:
    stop_id: str
    name: str
    description: str | None
    lat: float
    lon: float


@dataclass(frozen=True)
class Station:
    # The smallest stop_id of its platforms: stable while they do not change.
    station_id: str
    name: str
    # The common locality ("Bucuresti"), or the street when there is one platform.
    description: str | None
    lat: float
    lon: float
    platforms: tuple[Platform, ...]

    @property
    def stop_ids(self) -> list[str]:
        return [p.stop_id for p in self.platforms]


def normalize(name: str) -> str:
    """Case, diacritics and spacing do not matter: "Piața  Unirii" = "piata unirii"."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))
    return " ".join(plain.lower().split())


def distance_m(a: Platform, b: Platform) -> float:
    """Great-circle distance in metres."""
    lat1, lat2 = math.radians(a.lat), math.radians(b.lat)
    dlat, dlon = lat2 - lat1, math.radians(b.lon - a.lon)
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * 6_371_000 * math.asin(math.sqrt(h))


def group_platforms(platforms: list[Platform]) -> list[Station]:
    """Join same-name platforms, closest pairs first, within the two limits."""
    by_name: dict[str, list[Platform]] = defaultdict(list)
    for platform in platforms:
        by_name[normalize(platform.name)].append(platform)

    stations = []
    for items in by_name.values():
        groups = [[p] for p in items]
        member = list(range(len(items)))  # platform index -> group index
        pairs = sorted(
            (distance_m(items[i], items[j]), i, j)
            for i in range(len(items))
            for j in range(i + 1, len(items))
        )
        for meters, i, j in pairs:
            if meters > LINK_METERS:
                break
            gi, gj = member[i], member[j]
            if gi == gj:
                continue
            merged = groups[gi] + groups[gj]
            if max(distance_m(a, b) for a in merged for b in merged) > MAX_DIAMETER_METERS:
                continue
            groups[gi] = merged
            groups[gj] = []
            for k, g in enumerate(member):
                if g == gj:
                    member[k] = gi
        stations += [_station(g) for g in groups if g]
    return sorted(stations, key=lambda s: s.station_id)


def _station(platforms: list[Platform]) -> Station:
    platforms = sorted(platforms, key=lambda p: p.stop_id)
    # The most common spelling; on a tie, the one with diacritics (longer in NFKD).
    names = Counter(p.name for p in platforms)
    name = max(names, key=lambda n: (names[n], len(unicodedata.normalize("NFKD", n))))
    if len(platforms) == 1:
        description = platforms[0].description
    else:
        localities = {p.description.rsplit(",", 1)[-1].strip() for p in platforms if p.description}
        description = localities.pop() if len(localities) == 1 else None
    return Station(
        station_id=platforms[0].stop_id,
        name=name,
        description=description,
        lat=sum(p.lat for p in platforms) / len(platforms),
        lon=sum(p.lon for p in platforms) / len(platforms),
        platforms=tuple(platforms),
    )


# Stations change only with a new timetable version: computed once per version.
_cache: dict[int, list[Station]] = {}


def stations(session: Session) -> list[Station]:
    """Every station of the latest schedule version (surface transport only)."""
    feed_id = session.scalar(select(func.max(FeedVersion.id)))
    if feed_id is None:
        return []
    if feed_id not in _cache:
        rows = session.execute(
            select(Stop.stop_id, Stop.name, Stop.description, Stop.lat, Stop.lon).where(
                Stop.feed_version_id == feed_id, served_by_surface_transport()
            )
        )
        _cache.clear()
        _cache[feed_id] = group_platforms([Platform(*row) for row in rows])
    return _cache[feed_id]


def station_of(session: Session) -> dict[str, Station]:
    """stop_id -> its station, for the latest schedule version."""
    return {stop_id: station for station in stations(session) for stop_id in station.stop_ids}
