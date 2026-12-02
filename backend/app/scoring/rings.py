"""Priority rings. The radius orders seats. It never removes a person from an allowed ring.

Ring 1: inside both the seeker's radius and the job's hiring radius.
Ring 2: still inside the seeker's zone (home district plus two nearest), but outside a radius.
Ring 3: outside that zone, and only when the seeker has opted in.
No ring: outside the zone and the seeker did not opt in. That is their choice, not the radius.
"""

from __future__ import annotations

import math


def assign_ring(
    distance_km: float,
    seeker_radius_km: float,
    job_radius_km: float,
    in_zone: bool,
    outside_zone_ok: bool,
) -> int | None:
    seeker_radius = max(0.0, float(seeker_radius_km))
    job_radius = max(0.0, float(job_radius_km))
    inside_both = distance_km <= seeker_radius and distance_km <= job_radius
    if inside_both:
        return 1
    if in_zone:
        return 2
    if outside_zone_ok:
        return 3
    return None


def in_seeker_zone(seeker_district: str, job_district: str, sector_of) -> bool:
    """Zone = the seeker's district plus its two nearest districts."""
    return job_district in sector_of(seeker_district)


def fresher_reserve_seats(open_seats: int, share: float) -> int:
    """Seats held for first-time seekers at the start of a ring.

    ceil(share × seats). One open seat and a 30% share reserves that seat when
    a fresher has an edge. Zero seats reserves nothing.
    """
    seats = int(open_seats)
    if seats <= 0 or share <= 0:
        return 0
    return min(seats, math.ceil(seats * float(share) - 1e-9))


def ring_reason(ring: int, distance_km: float, first_time: bool) -> dict:
    km = int(round(distance_km))
    if first_time:
        en = f"Ring {ring}, {km} km, first job"
        ta = f"வளையம் {ring}, {km} கி.மீ., முதல் வேலை"
    else:
        en = f"Ring {ring}, {km} km"
        ta = f"வளையம் {ring}, {km} கி.மீ."
    return {"code": "ring", "en": en, "ta": ta}
