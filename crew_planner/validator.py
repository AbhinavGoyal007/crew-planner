"""Check a proposed plan against its timetable (brief 1d and page 2).

The validator checks feasibility and reporting only. A legal plan passes even when a better one
exists. It does not call the search, so it can check plans from any source, and the planner
runs it on every result before returning it.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from typing import Any

from .model import CREWS, Problem, Snapshot, snapshots
from .rules import check_duty

FIELDS = ("snapshot", "selected", "uncovered", "status")


def validate_plan(plan: Any, snapshot: Snapshot, crews: int = CREWS) -> list[str]:
    """Return every problem with the plan, in plain words. An empty list means it is accepted."""
    if not isinstance(plan, Mapping):
        return ["The plan must be a JSON object."]
    missing = [field for field in FIELDS if field not in plan]
    if missing:
        return [f"The plan is missing {', '.join(missing)}."]

    problems: list[str] = []

    # Snapshot label
    if plan["snapshot"] != snapshot.name:
        problems.append(f"The plan is labelled {plan['snapshot']!r} but the timetable is {snapshot.name!r}.")

    # Duty IDs
    selected = plan["selected"]
    if not _is_id_list(selected):
        problems.append("selected must be a list of duty IDs.")
        selected = []
    for duty_id in dict.fromkeys(selected):
        if duty_id not in snapshot.proposals:
            problems.append(f"Duty {duty_id} is not one of the proposed duties.")
    for duty_id in _repeated(selected):
        problems.append(f"Duty {duty_id} is selected more than once.")
    duties = [duty_id for duty_id in dict.fromkeys(selected) if duty_id in snapshot.proposals]

    # Crew limit: each crew takes at most one duty
    if len(selected) > crews:
        problems.append(f"{len(selected)} duties are selected but there are only {crews} crews.")

    # Overlaps: a leg can appear only once in the plan
    flown_by: dict[str, str] = {}
    for duty_id in duties:
        for leg_id in dict.fromkeys(snapshot.proposals[duty_id]):
            if leg_id in flown_by:
                problems.append(f"Leg {leg_id} is in both {flown_by[leg_id]} and {duty_id}.")
            else:
                flown_by[leg_id] = duty_id

    # Duty legality, against this snapshot's times
    for duty_id in duties:
        for violation in check_duty(duty_id, snapshot.proposals[duty_id], snapshot.legs).violations:
            problems.append(f"Duty {duty_id} is not legal: it {violation.message}.")

    # Uncovered list: every leg no selected duty flies, each exactly once
    should_be_uncovered = [leg_id for leg_id in snapshot.legs if leg_id not in flown_by]
    uncovered = plan["uncovered"]
    if not _is_id_list(uncovered):
        problems.append("uncovered must be a list of leg IDs.")
    else:
        for leg_id in _repeated(uncovered):
            problems.append(f"Leg {leg_id} is listed as uncovered more than once.")
        for leg_id in dict.fromkeys(uncovered):
            if leg_id not in snapshot.legs:
                problems.append(f"Uncovered leg {leg_id} is not in the timetable.")
            elif leg_id in flown_by:
                problems.append(f"Leg {leg_id} is listed as uncovered but {flown_by[leg_id]} flies it.")
        listed = set(uncovered)
        for leg_id in should_be_uncovered:
            if leg_id not in listed:
                problems.append(f"Leg {leg_id} is flown by no selected duty but is missing from uncovered.")

    # Status: COMPLETE only when every leg is flown (an empty timetable counts as complete)
    expected_status = "PARTIAL" if should_be_uncovered else "COMPLETE"
    if plan["status"] != expected_status:
        problems.append(
            f"status is {plan['status']!r} but should be {expected_status!r}: "
            f"{len(should_be_uncovered)} of {len(snapshot.legs)} legs are not flown."
        )

    return problems


def validate_named_plan(
    plan: Any, problem: Problem, snapshot_name: str | None = None, crews: int = CREWS
) -> tuple[str, list[str]]:
    """Check one plan against a timetable of the problem, chosen by name.

    The name defaults to the plan's own label. Returns (name, problems).
    """
    by_name = {snapshot.name: snapshot for snapshot in snapshots(problem)}
    if snapshot_name is None:
        if not isinstance(plan, Mapping):
            return ("plan", ["The plan must be a JSON object."])
        label = plan.get("snapshot")
        if not isinstance(label, str) or label not in by_name:
            return ("plan", [f"No timetable is named {label!r}. Timetables: {', '.join(by_name)}."])
        snapshot_name = label
    if snapshot_name not in by_name:
        return (
            snapshot_name,
            [f"No timetable is named {snapshot_name!r}. Timetables: {', '.join(by_name)}."],
        )
    return (snapshot_name, validate_plan(plan, by_name[snapshot_name], crews))


def validate_output(output: Any, problem: Problem, crews: int = CREWS) -> list[tuple[str, list[str]]]:
    """Check a whole output file: one plan for base, then one per update, in input order.

    Each plan is checked against the timetable its label names, so one missing or stray plan
    does not make every later plan look wrong. Returns (label, problems) pairs. The label
    "plans" holds problems with the list itself: a missing, extra or out-of-order plan.
    """
    if not isinstance(output, Mapping) or not isinstance(output.get("plans"), list):
        return [("plans", ['The output must be a JSON object with a "plans" list.'])]
    plans = output["plans"]
    expected = [snapshot.name for snapshot in snapshots(problem)]
    found = [plan.get("snapshot") if isinstance(plan, Mapping) else None for plan in plans]
    results: list[tuple[str, list[str]]] = []
    if found != expected:
        results.append(
            (
                "plans",
                [
                    f"Expected one plan per timetable, in this order: {', '.join(expected)}. "
                    f"Found: {', '.join(map(str, found)) or 'no plans'}."
                ],
            )
        )
    results.extend(validate_named_plan(plan, problem, crews=crews) for plan in plans)
    return results


def _is_id_list(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _repeated(items: list[str]) -> list[str]:
    return [item for item, count in Counter(items).items() if count > 1]
