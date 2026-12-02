"""Pin-to-pin kilometres. This prototype uses haversine on SQLite."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.scoring.geo import haversine_km


def batch_km(db: Session, pins: dict[tuple, tuple[float, float, float, float]]) -> dict[tuple, float]:
    """pins maps an opaque key to (lat1, lng1, lat2, lng2). The session is unused; distance is haversine."""
    del db
    return {key: haversine_km(lat1, lng1, lat2, lng2) for key, (lat1, lng1, lat2, lng2) in pins.items()}
