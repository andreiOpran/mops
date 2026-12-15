"""Departures from the first stop of each trip (US-17). See docs/model-date.md, section 2.2.

Apart from the arrivals: at the first stop these are measured differently
(decision 8), and the statistics of the arrivals must not include them.
"""

from datetime import date, datetime

from sqlalchemy import BigInteger, Date, DateTime, ForeignKey, Integer, SmallInteger, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Departure(Base):
    __tablename__ = "departures"
    # one departure per (service day, trip): reprocessing adds nothing
    __table_args__ = (UniqueConstraint("service_date", "trip_id"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    service_date: Mapped[date] = mapped_column(Date, nullable=False)
    feed_version_id: Mapped[int | None] = mapped_column(ForeignKey("feed_versions.id", ondelete="SET NULL"))
    trip_id: Mapped[str] = mapped_column(Text, nullable=False)
    route_id: Mapped[str] = mapped_column(Text, nullable=False)
    stop_id: Mapped[str] = mapped_column(Text, nullable=False)
    stop_sequence: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    delay_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    vehicle_id: Mapped[str | None] = mapped_column(Text)
