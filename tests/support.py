"""Helpers shared by the tests and tools/compare_strategies.py."""

from __future__ import annotations

import random
from collections.abc import Iterable, Mapping, Sequence
from itertools import pairwise
from typing import Any

from crew_planner.model import Problem, Snapshot, parse_problem, snapshots
from crew_planner.planner import check_all_duties
from crew_planner.validator import validate_plan

LegRow = tuple[str, str, str, int, int]  # id, origin, destination, depart, arrive
UpdateRow = tuple[str, str, int, int]  # name, leg, depart, arrive
LEG_FIELDS = ("id", "origin", "destination", "depart", "arrive")
UPDATE_FIELDS = ("name", "leg", "depart", "arrive")


def make_problem(
    legs: Iterable[LegRow],
    proposals: Mapping[str, Sequence[str]] | None = None,
    updates: Iterable[UpdateRow] = (),
) -> Problem:
    """Build a Problem from short tuples. It goes through the same parser as a JSON file."""
    return parse_problem(
        {
            "legs": [dict(zip(LEG_FIELDS, row, strict=True)) for row in legs],
            "proposals": {duty_id: list(leg_ids) for duty_id, leg_ids in (proposals or {}).items()},
            "updates": [dict(zip(UPDATE_FIELDS, row, strict=True)) for row in updates],
        }
    )


def all_snapshots(problem: Problem) -> list[Snapshot]:
    return list(snapshots(problem))


def honest_plan(snapshot: Snapshot, selected: Sequence[str]) -> dict[str, Any]:
    """A plan whose uncovered list and status are correct for the selected duties."""
    covered = {leg_id for duty_id in selected for leg_id in snapshot.proposals.get(duty_id, ())}
    uncovered = [leg_id for leg_id in snapshot.legs if leg_id not in covered]
    return {
        "snapshot": snapshot.name,
        "selected": list(selected),
        "uncovered": uncovered,
        "status": "PARTIAL" if uncovered else "COMPLETE",
    }


def greedy_longest_first(snapshot: Snapshot, crews: int = 2) -> list[str]:
    """The tempting shortcut: take the legal duty with the most legs, then the next that fits."""
    legal = [check for check in check_all_duties(snapshot).values() if check.legal]
    legal.sort(key=lambda check: (-len(check.legs), check.waiting))
    chosen: list[str] = []
    used: set[str] = set()
    for check in legal:
        leg_ids = {leg.id for leg in check.legs}
        if len(chosen) < crews and not leg_ids & used:
            chosen.append(check.duty_id)
            used |= leg_ids
    return chosen


def brute_force_best(snapshot: Snapshot, crews: int = 2) -> tuple[int, int, int]:
    """Best (legs covered, crews, waiting) over every subset of proposed duties.

    Written to share as little as possible with the planner: it walks all 2^n subsets instead
    of combinations of legal duties, uses the validator to decide feasibility, and recomputes
    coverage and waiting from the raw times.
    """
    duty_ids = list(snapshot.proposals)
    best: tuple[int, int, int] | None = None
    for mask in range(1 << len(duty_ids)):
        if mask.bit_count() > crews:
            continue
        chosen = [duty_id for index, duty_id in enumerate(duty_ids) if mask >> index & 1]
        if validate_plan(honest_plan(snapshot, chosen), snapshot, crews):
            continue
        covered = sum(len(snapshot.proposals[duty_id]) for duty_id in chosen)
        waiting = 0
        for duty_id in chosen:
            legs = [snapshot.legs[leg_id] for leg_id in snapshot.proposals[duty_id]]
            waiting += sum(after.depart - before.arrive for before, after in pairwise(legs))
        score = (-covered, len(chosen), waiting)
        if best is None or score < best:
            best = score
    assert best is not None  # the empty plan is always feasible
    return (-best[0], best[1], best[2])


def random_problem(
    rng: random.Random, max_legs: int = 10, max_duties: int = 12, max_updates: int = 5
) -> dict[str, Any]:
    """A random input within the brief's limits, built to sit near the rule boundaries.

    Legs come in short chains with connections of 10 to 25 minutes, so many proposed duties
    are close to the 15-minute and 90-minute limits. Some proposals are random picks of legs,
    which are usually illegal. Updates nudge times by a few minutes and accumulate.
    """
    stations = "ABCD"
    legs: list[dict[str, Any]] = []
    chains: list[list[str]] = []
    target = rng.randint(0, max_legs)
    while len(legs) < target:
        station, clock, chain = rng.choice(stations), rng.randrange(0, 120, 5), []
        for _ in range(rng.randint(1, 3)):
            if len(legs) == target:
                break
            destination = rng.choice([s for s in stations if s != station])
            duration = rng.randint(10, 35)
            leg_id = f"L{len(legs) + 1}"
            legs.append(
                {
                    "id": leg_id,
                    "origin": station,
                    "destination": destination,
                    "depart": clock,
                    "arrive": clock + duration,
                }
            )
            chain.append(leg_id)
            station, clock = destination, clock + duration + rng.randint(10, 25)
        chains.append(chain)

    by_id = {leg["id"]: leg for leg in legs}

    def walk() -> list[str]:
        # Follow real connections from leg to leg, like a planner grouping flights: each next
        # leg leaves from where the last one landed, 5 to 40 minutes later.
        path = [rng.choice(list(by_id))]
        for _ in range(rng.randint(0, 2)):
            last = by_id[path[-1]]
            onward = [
                leg["id"]
                for leg in legs
                if leg["id"] not in path
                and leg["origin"] == last["destination"]
                and 5 <= leg["depart"] - last["arrive"] <= 40
            ]
            if not onward:
                break
            path.append(rng.choice(onward))
        return path

    proposals: dict[str, list[str]] = {}
    for number in range(1, (rng.randint(0, max_duties) if legs else 0) + 1):
        kind = rng.random()
        if kind < 0.6:
            proposals[f"P{number}"] = walk()
        elif kind < 0.85:
            chain = rng.choice(chains)
            start = rng.randrange(len(chain))
            proposals[f"P{number}"] = chain[start : start + rng.randint(1, 3)]
        else:
            proposals[f"P{number}"] = rng.sample(list(by_id), rng.randint(1, min(3, len(legs))))

    times = {leg["id"]: (leg["depart"], leg["arrive"]) for leg in legs}
    updates: list[dict[str, Any]] = []
    for number in range(1, (rng.randint(0, max_updates) if legs else 0) + 1):
        leg_id = rng.choice(list(times))
        depart, arrive = times[leg_id]
        depart = max(0, depart + rng.randint(-10, 10))
        arrive = max(depart + 1, arrive + rng.randint(-10, 15))
        times[leg_id] = (depart, arrive)
        updates.append({"name": f"u{number}", "leg": leg_id, "depart": depart, "arrive": arrive})

    rng.shuffle(legs)  # the brief says legs may come in any order
    return {"legs": legs, "proposals": proposals, "updates": updates}
