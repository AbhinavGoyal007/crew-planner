"""Choosing the best plan for each timetable of the day (brief 1b and 1c)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import combinations
from typing import Any

from .model import CREWS, Problem, Snapshot, snapshots
from .rules import DutyCheck, check_duty
from .validator import validate_plan


class PlanRejected(RuntimeError):
    """The planner built a plan that its own validator rejects. That is a bug, so stop."""


@dataclass(frozen=True)
class CandidatePlan:
    """One way to staff the day: legal duties that share no leg, one crew each."""

    duties: tuple[str, ...]  # duty IDs, in proposal order
    legs_covered: int
    waiting: int  # minutes on the ground between consecutive legs, summed over the duties
    kept: int  # how many of these duties the previous timetable's plan also used
    positions: tuple[int, ...]  # where each duty sits in the proposals

    @property
    def crews(self) -> int:
        return len(self.duties)

    def rank(self) -> tuple[Any, ...]:
        """Sort key: smaller is better.

        The first three entries are the brief's rules, in the brief's order: most legs, then
        fewest crews, then least waiting. The brief accepts any plan that ties on all three; the
        last two entries settle those ties the same way every run. First keep as many of the
        previous plan's duties as possible, so a crew is not moved without a reason. Then take
        the duties that come first in the proposals.
        """
        return (-self.legs_covered, self.crews, self.waiting, -self.kept, self.positions)


def check_all_duties(snapshot: Snapshot) -> dict[str, DutyCheck]:
    """Every proposed duty checked against this snapshot's times, in proposal order."""
    return {
        duty_id: check_duty(duty_id, leg_ids, snapshot.legs)
        for duty_id, leg_ids in snapshot.proposals.items()
    }


def rank_plans(snapshot: Snapshot, crews: int = CREWS, previous: Sequence[str] = ()) -> list[CandidatePlan]:
    """Every plan the crews could fly in this snapshot, best first.

    This is an exhaustive search. It lists every group of up to `crews` legal duties that share
    no leg, including the empty plan, and sorts them by CandidatePlan.rank. Nothing is pruned
    on a guess, so the first plan is the best one under the brief's rules. The brief's limits
    (12 duties, 2 crews) give at most 1 + 12 + 66 = 79 groups to check.
    """
    position = {duty_id: index for index, duty_id in enumerate(snapshot.proposals)}
    legal = [check for check in check_all_duties(snapshot).values() if check.legal]
    previous_duties = set(previous)

    candidates: list[CandidatePlan] = []
    for size in range(min(crews, len(legal)) + 1):
        for group in combinations(legal, size):
            leg_ids = [leg.id for check in group for leg in check.legs]
            if len(leg_ids) != len(set(leg_ids)):
                continue  # two duties share a leg
            candidates.append(
                CandidatePlan(
                    duties=tuple(check.duty_id for check in group),
                    legs_covered=len(leg_ids),
                    waiting=sum(check.waiting for check in group),
                    kept=sum(check.duty_id in previous_duties for check in group),
                    positions=tuple(position[check.duty_id] for check in group),
                )
            )
    candidates.sort(key=CandidatePlan.rank)
    return candidates


def choose_plan(snapshot: Snapshot, crews: int = CREWS, previous: Sequence[str] = ()) -> CandidatePlan:
    """The best plan for one snapshot. The empty plan is always a candidate, so one exists."""
    return rank_plans(snapshot, crews, previous)[0]


def to_output(snapshot: Snapshot, chosen: CandidatePlan) -> dict[str, Any]:
    """The plan in the output format on page 2 of the brief."""
    covered = {leg_id for duty_id in chosen.duties for leg_id in snapshot.proposals[duty_id]}
    uncovered = [leg_id for leg_id in snapshot.legs if leg_id not in covered]
    return {
        "snapshot": snapshot.name,
        "selected": list(chosen.duties),
        "uncovered": uncovered,
        "status": "PARTIAL" if uncovered else "COMPLETE",
    }


def plan_day(problem: Problem, crews: int = CREWS) -> dict[str, list[dict[str, Any]]]:
    """Plan the base timetable, then re-plan after each update in order.

    Each snapshot gets the best plan for its own times, found from scratch. The previous plan
    only matters when the brief's rules leave a tie. Every plan passes the validator before it
    is returned.
    """
    plans: list[dict[str, Any]] = []
    previous: tuple[str, ...] = ()
    for snapshot in snapshots(problem):
        chosen = choose_plan(snapshot, crews, previous)
        plan = to_output(snapshot, chosen)
        problems = validate_plan(plan, snapshot, crews)
        if problems:
            raise PlanRejected(f"The plan for {snapshot.name} failed validation: " + " ".join(problems))
        plans.append(plan)
        previous = chosen.duties
    return {"plans": plans}
