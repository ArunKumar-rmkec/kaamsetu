"""District sectorisation: home district plus two nearest districts by haversine distance."""

from __future__ import annotations

import math


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


def nearest_ids(district_id: str, districts: dict[str, dict], k: int = 2) -> list[str]:
    home = districts[district_id]
    ranked = []
    for other_id, other in districts.items():
        if other_id == district_id:
            continue
        dist = haversine_km(home["lat"], home["lng"], other["lat"], other["lng"])
        ranked.append((dist, other_id))
    ranked.sort()
    return [district_id for _, district_id in ranked[:k]]


def sector_ids(district_id: str, districts: dict[str, dict]) -> set[str]:
    """Labour-market sector = the district itself and its two nearest districts."""
    return {district_id, *nearest_ids(district_id, districts, 2)}


def commute_km(seeker_district: str, job_district: str, districts: dict[str, dict]) -> float:
    """Same-district roles use a local 8 km hop. Cross-district uses haversine city-centre distance."""
    if seeker_district == job_district:
        return 8.0
    a = districts[seeker_district]
    b = districts[job_district]
    return haversine_km(a["lat"], a["lng"], b["lat"], b["lng"])


def has_pin(lat: float | None, lng: float | None) -> bool:
    """A stored 0,0 is 'no pin yet', not a point in the Gulf of Guinea."""
    if lat is None or lng is None:
        return False
    return abs(float(lat)) > 0.01 or abs(float(lng)) > 0.01


def distance_method(dialect_name: str) -> str:
    """Postgres uses PostGIS. SQLite, the local and stage fallback, uses haversine."""
    if dialect_name == "postgresql":
        return "postgis"
    return "haversine"


# Great-circle metres on WGS84, divided to kilometres. Used only when the engine is Postgres.
POSTGIS_DISTANCE_SQL = (
    "ST_DistanceSphere("
    "ST_SetSRID(ST_MakePoint(:lng1, :lat1), 4326), "
    "ST_SetSRID(ST_MakePoint(:lng2, :lat2), 4326)"
    ") / 1000.0"
)


def pair_distance_km(
    seeker_lat: float | None,
    seeker_lng: float | None,
    job_lat: float | None,
    job_lng: float | None,
    seeker_district: str,
    job_district: str,
    districts: dict[str, dict],
) -> tuple[float, str]:
    """Real pin-to-pin distance when both sides have a coordinate, else district centres.

    Returns (kilometres, source). source is 'haversine' or 'district-centre'.
    PostGIS is applied in batch by the matching service when the dialect is Postgres;
    this function is the SQLite path and the per-pair fallback.
    """
    if has_pin(seeker_lat, seeker_lng) and has_pin(job_lat, job_lng):
        return haversine_km(float(seeker_lat), float(seeker_lng), float(job_lat), float(job_lng)), "haversine"
    return commute_km(seeker_district, job_district, districts), "district-centre"
