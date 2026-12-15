"""ORM models. Importing this package registers every table on Base.metadata."""

from app.models.accounts import Favorite, User, UserSession
from app.models.arrivals import Arrival
from app.models.coverage import CollectionPeriod, ProcessedDay
from app.models.departures import Departure
from app.models.gtfs import (
    Agency,
    FeedVersion,
    Route,
    Service,
    ServiceException,
    Stop,
    StopTime,
    Trip,
)

__all__ = [
    "Agency",
    "Arrival",
    "CollectionPeriod",
    "Departure",
    "Favorite",
    "FeedVersion",
    "ProcessedDay",
    "Route",
    "Service",
    "ServiceException",
    "Stop",
    "StopTime",
    "Trip",
    "User",
    "UserSession",
]
