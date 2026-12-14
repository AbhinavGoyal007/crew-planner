"""Compare coverage and runtime of three ways to choose duties on the same random timetables.

    python3 -m tools.compare_strategies                      # the brief's limits
    python3 -m tools.compare_strategies --instances 5 --legs 40 --duties 60 --updates 0 --crews 6

Methods: the exhaustive search the planner uses, the "longest duty first" shortcut, and (when
ortools is installed) the CP-SAT model in crew_planner/cpsat.py. Inputs come from the tests'
generator, built to sit near the 15- and 90-minute limits. For each method it counts snapshots
where it covers fewer legs than the best, or the same legs with more crews or waiting.
"""

from __future__ import annotations

import argparse
import importlib.util
import random
import time
from collections.abc import Callable, Sequence

from crew_planner.model import Snapshot, parse_problem, snapshots
from crew_planner.planner import check_all_duties, choose_plan
from tests.support import greedy_longest_first, random_problem


def score(snapshot: Snapshot, duties: Sequence[str]) -> tuple[int, int, int]:
    checks = check_all_duties(snapshot)
    return (
        sum(len(checks[d].legs) for d in duties),
        len(duties),
        sum(checks[d].waiting for d in duties),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--instances", type=int, default=10_000, help="random timetables (default 10000)")
    parser.add_argument("--legs", type=int, default=10, help="most legs per timetable (brief: 10)")
    parser.add_argument("--duties", type=int, default=12, help="most proposed duties (brief: 12)")
    parser.add_argument("--updates", type=int, default=5, help="most updates (brief: 5)")
    parser.add_argument("--crews", type=int, default=2, help="crews (brief: 2)")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    crews = args.crews

    methods: dict[str, Callable[[Snapshot], Sequence[str]]] = {
        "exhaustive": lambda s: choose_plan(s, crews).duties,
        "greedy longest-first": lambda s: greedy_longest_first(s, crews),
    }
    if importlib.util.find_spec("ortools"):
        from crew_planner.cpsat import solve_cpsat

        methods["CP-SAT"] = lambda s: solve_cpsat(s, crews)

    rng = random.Random(args.seed)
    timetables = [
        snapshot
        for _ in range(args.instances)
        for snapshot in snapshots(parse_problem(random_problem(rng, args.legs, args.duties, args.updates)))
    ]
    results = {}
    for name, method in methods.items():
        started = time.perf_counter()
        chosen = [method(snapshot) for snapshot in timetables]
        results[name] = (chosen, (time.perf_counter() - started) / len(timetables))

    exhaustive = results["exhaustive"][0]
    best = [score(snapshot, duties) for snapshot, duties in zip(timetables, exhaustive, strict=True)]

    def share(count: int) -> str:
        return f"{count:,} ({100 * count / len(timetables):.1f}%)"

    print(
        f"{args.instances:,} random timetables, {len(timetables):,} snapshots "
        f"(up to {args.legs} legs, {args.duties} duties, {args.updates} updates; {crews} crews)\n"
    )
    print(f"{'method':<22}{'fewer legs':>16}{'same legs, worse':>20}{'time per snapshot':>20}")
    for name, (chosen, seconds) in results.items():
        fewer = worse = 0
        for snapshot, duties, top in zip(timetables, chosen, best, strict=True):
            legs, used, waiting = score(snapshot, duties)
            if legs < top[0]:
                fewer += 1
            elif (used, waiting) > top[1:]:
                worse += 1
        print(f"{name:<22}{share(fewer):>16}{share(worse):>20}{1000 * seconds:>17.3f} ms")


if __name__ == "__main__":
    main()
