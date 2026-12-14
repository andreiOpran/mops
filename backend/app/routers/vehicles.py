"""Current live vehicle positions for the web map (US-12)."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.db import get_session
from app.live_vehicles import live_vehicles
from app.schemas.vehicles import LiveVehicles

router = APIRouter(prefix="/api/vehicles", tags=["vehicles"])


@router.get("", response_model=LiveVehicles)
def get_live_vehicles(response: Response, session: Session = Depends(get_session)) -> LiveVehicles:
    """Current active surface vehicles, enriched with their next stop and estimated delay."""
    response.headers["Cache-Control"] = "no-store"
    return live_vehicles(session)
