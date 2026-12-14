"""The same choice written as a CP-SAT model (Google OR-Tools).

Optional. The planner does not use it and the core needs no packages. It is here as an
independent cross-check of the exhaustive search (tests/test_cpsat.py) and as the starting
point if the problem grows past what enumeration can handle. Needs: pip install ortools
"""

from __future__ import annotations

from .model import CREWS, Snapshot
from .planner import check_all_duties
from .rules import MAX_DUTY_SPAN


def solve_cpsat(snapshot: Snapshot, crews: int = CREWS) -> tuple[str, ...]:
    """Best duties for one snapshot under the brief's three rules (ties are left to the solver)."""
    from ortools.sat.python import cp_model

    legal = [check for check in check_all_duties(snapshot).values() if check.legal]
    model = cp_model.CpModel()

    # Variables: fly[d] is 1 when a crew flies duty d. Illegal duties get no variable at all.
    fly = {check.duty_id: model.new_bool_var(f"fly_{check.duty_id}") for check in legal}

    # Hard constraints: each leg is flown at most once, and each crew flies at most one duty.
    for leg_id in snapshot.legs:
        model.add_at_most_one(
            fly[check.duty_id] for check in legal if any(leg.id == leg_id for leg in check.legs)
        )
    model.add(sum(fly.values()) <= crews)

    # Objective: the brief's order (most legs, then fewest crews, then least waiting) as one
    # weighted sum. Total waiting is below crews * 90 minutes, so one crew is worth more than any
    # difference in waiting, and one leg is worth more than any difference in crews and waiting.
    most_waiting = crews * MAX_DUTY_SPAN
    crew_weight = most_waiting + 1
    leg_weight = crews * crew_weight + most_waiting + 1
    model.maximize(
        sum(
            fly[check.duty_id] * (leg_weight * len(check.legs) - crew_weight - check.waiting)
            for check in legal
        )
    )

    solver = cp_model.CpSolver()
    solver.parameters.num_workers = 1  # one worker gives the same answer every run
    status = solver.solve(model)
    if status != cp_model.OPTIMAL:
        raise RuntimeError(f"CP-SAT stopped without a proven optimum ({solver.status_name(status)}).")
    return tuple(check.duty_id for check in legal if solver.value(fly[check.duty_id]))
