"""Pin-to-pin kilometres. Haversine on SQLite. PostGIS ST_DistanceSphere on Postgres."""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.scoring.geo import POSTGIS_DISTANCE_SQL, distance_method, haversine_km


def batch_km(db: Session, pins: dict[tuple, tuple[float, float, float, float]]) -> dict[tuple, float]:
    """pins maps an opaque key to (lat1, lng1, lat2, lng2). Every value is a real pin."""
    if not pins:
        return {}
    bind = db.get_bind()
    dialect = bind.dialect.name if bind is not None else "sqlite"
    if distance_method(dialect) == "postgis":
        return _postgis_km(db, pins)
    return {key: haversine_km(lat1, lng1, lat2, lng2) for key, (lat1, lng1, lat2, lng2) in pins.items()}


def _postgis_km(db: Session, pins: dict[tuple, tuple[float, float, float, float]]) -> dict[tuple, float]:
    keys = list(pins)
    params: dict[str, float | int] = {}
    values = []
    for index, key in enumerate(keys):
        lat1, lng1, lat2, lng2 = pins[key]
        params[f"lat1_{index}"] = lat1
        params[f"lng1_{index}"] = lng1
        params[f"lat2_{index}"] = lat2
        params[f"lng2_{index}"] = lng2
        values.append(
            f"(CAST(:lat1_{index} AS float8), CAST(:lng1_{index} AS float8), "
            f"CAST(:lat2_{index} AS float8), CAST(:lng2_{index} AS float8), {index})"
        )
    point_sql = POSTGIS_DISTANCE_SQL.replace(":lat1", "v.lat1").replace(":lng1", "v.lng1").replace(":lat2", "v.lat2").replace(":lng2", "v.lng2")
    statement = text(
        f"SELECT v.idx AS idx, {point_sql} AS km FROM (VALUES {', '.join(values)}) "
        "AS v(lat1, lng1, lat2, lng2, idx)"
    )
    found: dict[tuple, float] = {}
    for row in db.execute(statement, params):
        found[keys[int(row.idx)]] = float(row.km)
    missing = [key for key in keys if key not in found]
    for key in missing:
        lat1, lng1, lat2, lng2 = pins[key]
        found[key] = haversine_km(lat1, lng1, lat2, lng2)
    return found
