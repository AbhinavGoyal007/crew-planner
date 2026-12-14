"""A plain-language account of each decision, for the planner reading the plan.

It answers the brief's opening question for each update: what changed, which duties became
unusable and why, what the crews should fly now, and why that plan beat the next best one.
It reuses the planner's own functions, so the explanation cannot disagree with the output.
"""

from __future__ import annotations

from .model import CREWS, Problem, Snapshot, Update, snapshots
from .planner import CandidatePlan, check_all_duties, rank_plans, to_output
from .rules import DutyCheck


def explain_day(problem: Problem, crews: int = CREWS) -> str:
    lines: list[str] = []
    before: Snapshot | None = None
    before_checks: dict[str, DutyCheck] = {}
    before_plan: CandidatePlan | None = None

    for snapshot, update in zip(snapshots(problem), (None, *problem.updates), strict=True):
        checks = check_all_duties(snapshot)
        ranked = rank_plans(snapshot, crews, before_plan.duties if before_plan else ())
        best = ranked[0]
        plan = to_output(snapshot, best)

        if lines:
            lines.append("")
        lines.append(_heading(snapshot, update, before))
        if update is None:
            lines.append(
                f"{_count(len(snapshot.legs), 'leg')}, "
                f"{_count(len(snapshot.proposals), 'proposed duty', 'proposed duties')}, "
                f"{_count(crews, 'crew')}"
            )

        lines.append("Duties")
        lines.extend(_duty_table(checks))

        if update is not None:
            lines.append("What changed")
            lines.append(f"  {_duties_using(snapshot, update.leg)}")
            lines.extend(
                f"  {change}"
                for change in _legality_changes(before_checks, checks)
                or ["No duty changed between legal and not legal."]
            )

        lines.append(f"Chosen: {_names(best)}")
        lines.append(
            f"  {best.legs_covered} of {_count(len(snapshot.legs), 'leg')}, {_count(best.crews, 'crew')}, "
            f"{best.waiting} min waiting -> {plan['status']}"
            + (f", uncovered: {', '.join(plan['uncovered'])}" if plan["uncovered"] else "")
        )
        if before_plan is not None:
            lines.append(f"  Against the previous plan: {_plan_diff(before_plan, best)}")
        lines.append(f"  Compared {_count(len(ranked), 'possible plan')}. {_why_not_next(ranked)}")

        before, before_checks, before_plan = snapshot, checks, best

    return "\n".join(lines)


def _heading(snapshot: Snapshot, update: Update | None, before: Snapshot | None) -> str:
    if update is None or before is None:
        return f"== {snapshot.name} =="
    old = before.legs[update.leg]
    return (
        f"== {snapshot.name}: {update.leg} now departs {update.depart} and arrives "
        f"{update.arrive} (was {old.depart}-{old.arrive}) =="
    )


def _duty_table(checks: dict[str, DutyCheck]) -> list[str]:
    if not checks:
        return ["  (no proposed duties)"]
    rows = []
    for check in checks.values():
        route = " > ".join(leg.id for leg in check.legs)
        times = f"{check.legs[0].depart}-{check.legs[-1].arrive}" if check.legs else "-"
        rows.append(
            (
                check.duty_id,
                route,
                times,
                f"span {check.span}",
                f"wait {check.waiting}",
                "legal" if check.legal else "NOT LEGAL",
            )
        )
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    lines = []
    for row, check in zip(rows, checks.values(), strict=True):
        cells = (cell.ljust(width) for cell, width in zip(row, widths, strict=True))
        lines.append(("  " + "  ".join(cells)).rstrip())
        for violation in check.violations:
            lines.append(f"      {violation.rule}: {violation.message}")
    return lines


def _duties_using(snapshot: Snapshot, leg_id: str) -> str:
    duties = [duty_id for duty_id, leg_ids in snapshot.proposals.items() if leg_id in leg_ids]
    if not duties:
        return f"{leg_id} is in no proposed duty."
    return f"{leg_id} is in {', '.join(duties)}."


def _legality_changes(before: dict[str, DutyCheck], now: dict[str, DutyCheck]) -> list[str]:
    changes = []
    for duty_id, check in now.items():
        if before[duty_id].legal and not check.legal:
            rules = ", ".join(violation.rule for violation in check.violations)
            changes.append(f"{duty_id} is no longer legal ({rules}).")
        elif not before[duty_id].legal and check.legal:
            changes.append(f"{duty_id} is legal again.")
    return changes


def _count(number: int, noun: str, plural: str | None = None) -> str:
    return f"{number} {noun if number == 1 else plural or noun + 's'}"


def _names(plan: CandidatePlan) -> str:
    return " + ".join(plan.duties) if plan.duties else "no duties"


def _plan_diff(before: CandidatePlan, now: CandidatePlan) -> str:
    kept = [duty for duty in now.duties if duty in before.duties]
    dropped = [duty for duty in before.duties if duty not in now.duties]
    added = [duty for duty in now.duties if duty not in before.duties]
    if not dropped and not added:
        return "no change."
    parts = []
    if kept:
        parts.append(f"keep {', '.join(kept)}")
    if dropped:
        parts.append(f"drop {', '.join(dropped)}")
    if added:
        parts.append(f"add {', '.join(added)}")
    return "; ".join(parts) + "."


def _why_not_next(ranked: list[CandidatePlan]) -> str:
    """Name the first rule that separates the chosen plan from the runner-up."""
    if len(ranked) == 1:
        return "No other plan is possible."
    best, second = ranked[0], ranked[1]
    name = _names(second)
    if second.legs_covered != best.legs_covered:
        fewer = best.legs_covered - second.legs_covered
        return f"Next best, {name}, covers {_count(second.legs_covered, 'leg')} ({fewer} fewer)."
    if second.crews != best.crews:
        return (
            f"Next best, {name}, covers the same {_count(best.legs_covered, 'leg')} "
            f"but needs {_count(second.crews, 'crew')} instead of {best.crews}."
        )
    if second.waiting != best.waiting:
        return (
            f"Next best, {name}, covers the same legs with the same crews "
            f"but waits {second.waiting} min instead of {best.waiting}."
        )
    if second.kept != best.kept:
        return (
            f"Next best, {name}, ties on legs, crews and waiting; the chosen plan keeps "
            f"{best.kept} of the previous duties instead of {second.kept}."
        )
    return (
        f"Next best, {name}, ties on every rule in the brief; "
        f"the chosen plan's duties come first in the proposals."
    )
