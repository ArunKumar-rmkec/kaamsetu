"""Print the sandbox numbers the deck is allowed to quote. Computed, never typed in.

Run: python -m app.sandbox
"""

from __future__ import annotations

import json
import time

from sqlalchemy import func, select

from app.config import FRESHER_MIN_SHARE
from app.db import SessionLocal, engine
from app.models import Job, SeekerProfile
from app.scoring.allocate import allocate_rings
from app.scoring.geo import distance_method
from app.services.matching_service import build_population_edges
from app.services.simulation import _snapshot, simulate_four_weeks


def sandbox_numbers(db) -> dict:
    seekers, jobs = _snapshot(db)
    rows, openings = build_population_edges(seekers, jobs)
    edges = [
        (row["seeker_id"], row["job_id"], row["final_score"], int(row["ring"]))
        for row in rows
        if row.get("ring")
    ]
    freshers = {row["seeker_id"] for row in rows if row.get("first_time")}
    started = time.perf_counter()
    allocate_rings(edges, openings, fresher_ids=freshers, fresher_min_share=FRESHER_MIN_SHARE)
    allocator_seconds = time.perf_counter() - started
    report = simulate_four_weeks(db)
    ranking = report["ranking"]
    kaamsetu = report["kaamsetu"]
    return {
        "label": "SIMULATED",
        "district": "Thanjavur",
        "not_a_field_result": True,
        "seekers": report["seekers"],
        "jobs": int(db.scalar(select(func.count()).select_from(Job)) or 0),
        "jobs_cleared": report["jobs"],
        "jobs_note": "jobs is every seeded listing. jobs_cleared is what the 4-week comparison uses: passed listings from a verified employer. Flagged listings stay out.",
        "coverage": {
            "meaning": "share of seekers shown to at least one employer over 4 simulated weeks",
            "ranking": ranking["share_with_at_least_one"],
            "kaamsetu": kaamsetu["share_with_at_least_one"],
        },
        "exposure_gini": {
            "ranking": ranking["gini"],
            "kaamsetu": kaamsetu["gini"],
            "lower_is_fairer": True,
        },
        "first_time_hire_share": {
            "ranking": ranking["first_time_hire_share"],
            "kaamsetu": kaamsetu["first_time_hire_share"],
        },
        "allocator_seconds": round(allocator_seconds, 3),
        "solver": "ortools",
        "distance": distance_method(engine.dialect.name),
        "database": engine.dialect.name,
        "disclaimer": report["disclaimer"],
    }


def main() -> None:
    db = SessionLocal()
    try:
        print(json.dumps(sandbox_numbers(db), indent=2))
    finally:
        db.close()


if __name__ == "__main__":
    main()
