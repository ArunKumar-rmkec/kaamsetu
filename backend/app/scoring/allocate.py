"""District allocation.

KaamSetu mode: two-phase minimum-cost flow on OR-Tools SimpleMinCostFlow.
Phase 1 gives every seeker who still has a free slot at most one job, before
phase 2 fills each seeker's remaining cap. Cost falls as the score rises, so
minimum cost is maximum score among maximum flows.

Ring mode (allocate_rings) runs that same flow inside every ring. Pass 1 walks
ring 1, then 2, then 3, and inside each ring reserves a fresher share before
giving anyone a first seat. Pass 2 fills leftover caps in the same ring order,
so a second seat waits until every ring has had its first-seat pass.

Ranking mode: one greedy pass. The same caps apply, but the highest scores take
a seeker's full cap before later seekers are considered. There is no min-1 phase.

networkx remains as a parity solver. The live path is OR-Tools.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable

import networkx as nx
from ortools.graph.python import min_cost_flow

from app.scoring.rings import fresher_reserve_seats

# Final scores top out near 1.34 (relevance 1 + fairness). Stay positive.
_SCORE_OFFSET = 1.5
# Higher than any real match-path cost, so the solver only uses this arc for
# supply it cannot place. That makes the placed flow a minimum-cost maximum flow.
_DUMP_COST = 10_000_000


def allocate(
    edges: list[tuple[str, str, float]],
    job_openings: dict[str, int],
    mode: str = "kaamsetu",
    seeker_cap: int = 3,
    seeker_caps: dict[str, int] | None = None,
    solver: str = "ortools",
) -> list[tuple[str, str]]:
    """edges are (seeker_id, job_id, score). Higher score is a better match.

    seeker_caps, when set, is the remaining slot count per seeker and overrides
    the flat seeker_cap. Job openings are remaining seats.
    """

    def cap_of(seeker_id: str) -> int:
        if seeker_caps is None:
            return seeker_cap
        return max(0, int(seeker_caps.get(seeker_id, seeker_cap)))

    clean = [(s, j, float(score)) for s, j, score in edges if job_openings.get(j, 0) > 0 and cap_of(s) > 0]
    if mode == "ranking":
        return _greedy(clean, job_openings, cap_of)
    if mode != "kaamsetu":
        raise ValueError(f"unknown allocation mode: {mode}")

    phase1 = _min_cost(clean, job_openings, lambda seeker_id: 1 if cap_of(seeker_id) >= 1 else 0, solver)
    taken = set(phase1)
    used_jobs: Counter[str] = Counter(job for _, job in phase1)
    remaining_openings = {job: max(0, seats - used_jobs[job]) for job, seats in job_openings.items()}
    phase2_edges = [
        (s, j, score) for s, j, score in clean if (s, j) not in taken and remaining_openings.get(j, 0) > 0 and cap_of(s) > 1
    ]
    phase1_seekers = {seeker for seeker, _job in phase1}

    def phase2_cap(seeker_id: str) -> int:
        used = 1 if seeker_id in phase1_seekers else 0
        return max(0, cap_of(seeker_id) - used)

    phase2 = _min_cost(phase2_edges, remaining_openings, phase2_cap, solver)
    return phase1 + phase2


def allocate_rings(
    edges: list[tuple[str, str, float, int]],
    job_openings: dict[str, int],
    seeker_cap: int = 3,
    seeker_caps: dict[str, int] | None = None,
    fresher_ids: set[str] | None = None,
    fresher_min_share: float = 0.30,
    solver: str = "ortools",
) -> list[tuple[str, str]]:
    """edges are (seeker_id, job_id, score, ring). Ring is 1, 2, or 3.

    A pair that is outside the zone without opt-in is simply absent. The radius
    never deletes an edge that was allowed into a ring.
    """
    freshers = fresher_ids or set()

    def cap_of(seeker_id: str) -> int:
        if seeker_caps is None:
            return seeker_cap
        return max(0, int(seeker_caps.get(seeker_id, seeker_cap)))

    best: dict[tuple[str, str], tuple[float, int]] = {}
    for seeker_id, job_id, score, ring in edges:
        ring_n = int(ring)
        if ring_n not in (1, 2, 3):
            continue
        if job_openings.get(job_id, 0) <= 0 or cap_of(seeker_id) <= 0:
            continue
        key = (seeker_id, job_id)
        current = best.get(key)
        if current is None or score > current[0]:
            best[key] = (float(score), ring_n)

    remaining_open = {job: int(seats) for job, seats in job_openings.items()}
    seekers = {seeker for seeker, _job in best}
    remaining_cap = {seeker: cap_of(seeker) for seeker in seekers}
    assigned: list[tuple[str, str]] = []
    assigned_set: set[tuple[str, str]] = set()

    def take(pairs: list[tuple[str, str]]) -> None:
        for seeker_id, job_id in pairs:
            if (seeker_id, job_id) in assigned_set:
                continue
            if remaining_open.get(job_id, 0) <= 0 or remaining_cap.get(seeker_id, 0) <= 0:
                continue
            assigned.append((seeker_id, job_id))
            assigned_set.add((seeker_id, job_id))
            remaining_open[job_id] -= 1
            remaining_cap[seeker_id] -= 1

    def ring_edges(ring: int) -> list[tuple[str, str, float]]:
        rows = []
        for (seeker_id, job_id), (score, edge_ring) in best.items():
            if edge_ring != ring:
                continue
            if (seeker_id, job_id) in assigned_set:
                continue
            if remaining_open.get(job_id, 0) <= 0 or remaining_cap.get(seeker_id, 0) <= 0:
                continue
            rows.append((seeker_id, job_id, score))
        return rows

    # Pass 1: one fair seat per seeker, ring by ring, freshers reserved first.
    seated: set[str] = set()
    for ring in (1, 2, 3):
        reserve_open = {
            job: fresher_reserve_seats(seats, fresher_min_share)
            for job, seats in remaining_open.items()
            if seats > 0
        }
        pool = ring_edges(ring)
        fresher_edges = [
            (seeker_id, job_id, score)
            for seeker_id, job_id, score in pool
            if seeker_id in freshers and seeker_id not in seated and reserve_open.get(job_id, 0) > 0
        ]
        fresher_caps = {seeker_id: 1 for seeker_id, _job, _score in fresher_edges}
        reserved = allocate(
            fresher_edges,
            reserve_open,
            mode="kaamsetu",
            seeker_caps=fresher_caps,
            solver=solver,
        )
        take(reserved)
        seated.update(seeker for seeker, _job in reserved)

        rest = [
            (seeker_id, job_id, score)
            for seeker_id, job_id, score in ring_edges(ring)
            if seeker_id not in seated
        ]
        rest_caps = {seeker_id: 1 for seeker_id, _job, _score in rest}
        firsts = allocate(rest, dict(remaining_open), mode="kaamsetu", seeker_caps=rest_caps, solver=solver)
        take(firsts)
        seated.update(seeker for seeker, _job in firsts)

    # Pass 2: extra seats, still ring by ring, after every ring has had a first chance.
    for ring in (1, 2, 3):
        pool = ring_edges(ring)
        caps = {seeker_id: remaining_cap.get(seeker_id, 0) for seeker_id, _job, _score in pool}
        extras = allocate(pool, dict(remaining_open), mode="kaamsetu", seeker_caps=caps, solver=solver)
        take(extras)
    return assigned


def _greedy(
    edges: list[tuple[str, str, float]],
    job_openings: dict[str, int],
    cap_of: Callable[[str], int],
) -> list[tuple[str, str]]:
    ordered = sorted(edges, key=lambda item: (-item[2], item[0], item[1]))
    seeker_count: Counter[str] = Counter()
    job_count: Counter[str] = Counter()
    chosen: list[tuple[str, str]] = []
    for seeker_id, job_id, _score in ordered:
        if seeker_count[seeker_id] >= cap_of(seeker_id):
            continue
        if job_count[job_id] >= job_openings.get(job_id, 0):
            continue
        seeker_count[seeker_id] += 1
        job_count[job_id] += 1
        chosen.append((seeker_id, job_id))
    return chosen


def _min_cost(
    edges: list[tuple[str, str, float]],
    job_openings: dict[str, int],
    cap_of: Callable[[str], int],
    solver: str,
) -> list[tuple[str, str]]:
    if solver == "networkx":
        return _min_cost_networkx(edges, job_openings, cap_of)
    if solver != "ortools":
        raise ValueError(f"unknown solver: {solver}")
    return _min_cost_ortools(edges, job_openings, cap_of)


def _collapsed(edges: list[tuple[str, str, float]]) -> list[tuple[str, str, float]]:
    best: dict[tuple[str, str], float] = {}
    for seeker_id, job_id, score in edges:
        key = (seeker_id, job_id)
        if key not in best or score > best[key]:
            best[key] = score
    return [(seeker_id, job_id, score) for (seeker_id, job_id), score in best.items()]


def _unit_cost(score: float) -> int:
    return max(0, int(round((_SCORE_OFFSET - score) * 1000)))


def _min_cost_ortools(
    edges: list[tuple[str, str, float]],
    job_openings: dict[str, int],
    cap_of: Callable[[str], int],
) -> list[tuple[str, str]]:
    arcs = []
    for seeker_id, job_id, score in _collapsed(edges):
        if cap_of(seeker_id) <= 0 or int(job_openings.get(job_id, 0)) <= 0:
            continue
        arcs.append((seeker_id, job_id, _unit_cost(score)))
    if not arcs:
        return []
    seekers = sorted({seeker_id for seeker_id, _job, _cost in arcs})
    jobs = sorted({job_id for _seeker, job_id, _cost in arcs})
    seeker_node = {seeker_id: index for index, seeker_id in enumerate(seekers, start=2)}
    job_node = {job_id: index for index, job_id in enumerate(jobs, start=2 + len(seekers))}
    source, sink = 0, 1
    flow = min_cost_flow.SimpleMinCostFlow()
    supply = 0
    for seeker_id in seekers:
        cap = int(cap_of(seeker_id))
        if cap <= 0:
            continue
        flow.add_arc_with_capacity_and_unit_cost(source, seeker_node[seeker_id], cap, 0)
        supply += cap
    if supply <= 0:
        return []
    for seeker_id, job_id, cost in arcs:
        flow.add_arc_with_capacity_and_unit_cost(seeker_node[seeker_id], job_node[job_id], 1, cost)
    for job_id in jobs:
        seats = int(job_openings.get(job_id, 0))
        if seats > 0:
            flow.add_arc_with_capacity_and_unit_cost(job_node[job_id], sink, seats, 0)
    flow.add_arc_with_capacity_and_unit_cost(source, sink, supply, _DUMP_COST)
    flow.set_node_supply(source, supply)
    flow.set_node_supply(sink, -supply)
    status = flow.solve()
    if status != flow.OPTIMAL:
        raise RuntimeError(f"OR-Tools min-cost flow status {status}")
    seeker_by_node = {node: seeker_id for seeker_id, node in seeker_node.items()}
    job_by_node = {node: job_id for job_id, node in job_node.items()}
    chosen: list[tuple[str, str]] = []
    for index in range(flow.num_arcs()):
        if flow.flow(index) <= 0:
            continue
        seeker_id = seeker_by_node.get(flow.tail(index))
        job_id = job_by_node.get(flow.head(index))
        if seeker_id is None or job_id is None:
            continue
        chosen.append((seeker_id, job_id))
    return chosen


def _min_cost_networkx(
    edges: list[tuple[str, str, float]],
    job_openings: dict[str, int],
    cap_of: Callable[[str], int],
) -> list[tuple[str, str]]:
    clean = _collapsed(edges)
    if not clean:
        return []
    graph = nx.DiGraph()
    seekers: set[str] = set()
    jobs: set[str] = set()
    for seeker_id, job_id, score in clean:
        if cap_of(seeker_id) <= 0 or int(job_openings.get(job_id, 0)) <= 0:
            continue
        seekers.add(seeker_id)
        jobs.add(job_id)
        graph.add_edge(f"s:{seeker_id}", f"j:{job_id}", capacity=1, weight=_unit_cost(score))
    linked_seekers = [seeker_id for seeker_id in seekers if cap_of(seeker_id) > 0]
    if not linked_seekers or not jobs:
        return []
    for seeker_id in linked_seekers:
        graph.add_edge("SRC", f"s:{seeker_id}", capacity=int(cap_of(seeker_id)), weight=0)
    for job_id in jobs:
        seats = int(job_openings.get(job_id, 0))
        if seats > 0:
            graph.add_edge(f"j:{job_id}", "SNK", capacity=seats, weight=0)
    if graph.number_of_edges() == 0:
        return []
    flow = nx.max_flow_min_cost(graph, "SRC", "SNK")
    chosen: list[tuple[str, str]] = []
    for seeker_id in linked_seekers:
        row = flow.get(f"s:{seeker_id}", {})
        for job_id in jobs:
            if row.get(f"j:{job_id}", 0) > 0:
                chosen.append((seeker_id, job_id))
    return chosen
