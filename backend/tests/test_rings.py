"""Rings never exclude. Freshers keep a minimum share inside every ring."""

from __future__ import annotations

import random
import time

from app.catalog import PLACES
from app.scoring.allocate import allocate, allocate_rings
from app.scoring.geo import haversine_km
from app.scoring.rings import assign_ring, fresher_reserve_seats, ring_reason


def test_radius_does_not_drop_anyone_inside_an_allowed_ring():
    assert assign_ring(40, 10, 10, in_zone=True, outside_zone_ok=False) == 2
    only_far = allocate_rings([("far", "job", 0.4, 2)], {"job": 1}, seeker_cap=1, fresher_ids=set())
    assert only_far == [("far", "job")]
    # Ring 1 is filled first even when the ring-2 score is higher.
    both = allocate_rings(
        [("near", "job", 0.2, 1), ("far", "job", 0.99, 2)],
        {"job": 1},
        seeker_cap=1,
        fresher_ids=set(),
    )
    assert ("far", "job") in {(seeker, job) for seeker, job in allocate_rings(
        [("far", "job", 0.99, 2)],
        {"job": 1},
        seeker_cap=1,
        fresher_ids=set(),
    )}
    assert both == [("near", "job")]


def test_freshers_get_their_minimum_share_in_each_ring():
    share = 0.30
    freshers = {f"f{i}" for i in range(1, 5)}
    edges = []
    for name in ("e1", "e2", "e3", "e4", "e5", "e6"):
        edges.append((name, "A", 0.95, 1))
    for name in ("f1", "f2", "f3"):
        edges.append((name, "A", 0.20, 1))
    for name in ("h1", "h2", "h3", "h4"):
        edges.append((name, "B", 0.90, 2))
    for name in ("f1", "f2", "f3", "f4"):
        edges.append((name, "B", 0.15, 2))
    # Disjoint caps would also work; cap 1 and shared fresher ids across jobs is fine
    # because the two jobs do not compete for the same seats.
    chosen = allocate_rings(
        edges,
        {"A": 4, "B": 5},
        seeker_cap=1,
        fresher_ids=freshers,
        fresher_min_share=share,
    )
    ring1 = [seeker for seeker, job in chosen if job == "A"]
    ring2 = [seeker for seeker, job in chosen if job == "B"]
    assert sum(seeker in freshers for seeker in ring1) >= fresher_reserve_seats(4, share)
    assert sum(seeker in freshers for seeker in ring2) >= fresher_reserve_seats(5, share)
    assert len(ring1) == 4
    assert len(ring2) == 5


def test_outside_zone_without_opt_in_is_never_matched():
    assert assign_ring(80, 10, 10, in_zone=False, outside_zone_ok=False) is None
    assert assign_ring(80, 10, 10, in_zone=False, outside_zone_ok=True) == 3
    edges = []
    for seeker_id, distance, opted in (
        ("inside", 4, False),
        ("out_no", 80, False),
        ("out_yes", 90, True),
    ):
        ring = assign_ring(distance, 10, 10, in_zone=distance < 50, outside_zone_ok=opted)
        if ring is not None:
            edges.append((seeker_id, "job", 0.5, ring))
    chosen = {seeker for seeker, _job in allocate_rings(edges, {"job": 2}, seeker_cap=1, fresher_ids=set())}
    assert "out_no" not in chosen
    assert chosen == {"inside", "out_yes"}


def test_ring_reason_names_the_ring_and_a_first_job():
    assert ring_reason(1, 6.04, True)["en"] == "Ring 1, 6 km, first job"
    assert ring_reason(2, 18.2, False)["en"] == "Ring 2, 18 km"


def test_ortools_matches_networkx_on_the_v1_cases():
    cases = [
        (
            [("a", "j1", 0.9), ("a", "j2", 0.8), ("a", "j3", 0.7), ("a", "j4", 0.6)],
            {"j1": 5, "j2": 5, "j3": 5, "j4": 5},
            3,
        ),
        (
            [("a", "j1", 0.95), ("a", "j2", 0.90), ("b", "j1", 0.50), ("b", "j2", 0.10), ("c", "j1", 0.40)],
            {"j1": 2, "j2": 1},
            3,
        ),
        ([("low", "only", 0.2), ("high", "only", 0.9)], {"only": 1}, 1),
    ]
    for edges, openings, cap in cases:
        ortools = allocate(edges, openings, mode="kaamsetu", seeker_cap=cap, solver="ortools")
        network = allocate(edges, openings, mode="kaamsetu", seeker_cap=cap, solver="networkx")
        assert set(ortools) == set(network)


def test_allocator_under_two_seconds_on_thanjavur_scale():
    rng = random.Random(42)
    towns = [place for place in PLACES if place["district_id"] == "thanjavur"]
    seekers = []
    for index in range(200):
        town = towns[index % len(towns)]
        seekers.append(
            (
                f"s{index}",
                town["lat"] + rng.uniform(-0.03, 0.03),
                town["lng"] + rng.uniform(-0.03, 0.03),
                index % 3 == 0,
            )
        )
    jobs = []
    for index in range(60):
        town = towns[index % len(towns)]
        jobs.append((f"j{index}", town["lat"], town["lng"], 4 if index % 3 else 2))
    edges = []
    freshers = set()
    for seeker_id, lat, lng, first_time in seekers:
        if first_time:
            freshers.add(seeker_id)
        for job_id, job_lat, job_lng, _seats in jobs:
            distance = haversine_km(lat, lng, job_lat, job_lng)
            ring = assign_ring(distance, 10, 10, in_zone=True, outside_zone_ok=False)
            if ring is None:
                continue
            edges.append((seeker_id, job_id, 0.45 + (distance % 5) / 20, ring))
    openings = {job_id: seats for job_id, _lat, _lng, seats in jobs}
    started = time.perf_counter()
    allocate_rings(edges, openings, seeker_cap=3, fresher_ids=freshers, fresher_min_share=0.30)
    elapsed = time.perf_counter() - started
    assert elapsed < 2.0, f"allocator took {elapsed:.2f}s"
