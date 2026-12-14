"""When the collector worked (US-09). See docs/model-date.md, section 2.2."""

from datetime import datetime

from sqlalchemy import DateTime, Integer
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class CollectionPeriod(Base):
    """A stretch of time without interruptions in the collection. The time
    between two periods is a gap in the data."""

    __tablename__ = "collection_periods"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # first and last successful poll
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, unique=True)
    ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
