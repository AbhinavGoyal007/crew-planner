"""Duty rules from the brief.

The planner, the validator and the explanations all call check_duty, so there is one definition
of a legal duty. Each rule has a short code and the sentence of the brief it comes from.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise

from .model import Leg

MAX_LEGS = 3  # brief 1: a duty is one to three legs
MIN_CONNECTION = 15  # brief 1a: minutes from an arrival to the next departure
MAX_DUTY_SPAN = 90  # brief 1a: minutes from the first departure to the final arrival

RULES: dict[str, str] = {
    "leg-count": "Brief 1: a duty is a sequence of one to three legs.",
    "repeated-leg": "Brief page 2: a duty lists distinct legs.",
    "same-station": "Brief 1a: consecutive legs must meet at the same station.",
    "min-connection": "Brief 1a: at least 15 minutes between an arrival and the next departure.",
    "max-duty-span": (
        "Brief 1a: at most 90 minutes from the first departure to the final arrival, "
        "including waits. This also applies to a single leg."
    ),
}


@dataclass(frozen=True)
class Violation:
    rule: str  # a key of RULES
    message: str  # what this duty does wrong, in plain words, to follow "the duty ..."


@dataclass(frozen=True)
class DutyCheck:
    """One proposed duty measured against one timetable."""

    duty_id: str
    legs: tuple[Leg, ...]
    violations: tuple[Violation, ...]

    @property
    def legal(self) -> bool:
        return not self.violations

    @property
    def span(self) -> int:
        """Minutes from the first departure to the final arrival."""
        return self.legs[-1].arrive - self.legs[0].depart if self.legs else 0

    @property
    def waiting(self) -> int:
        """Minutes on the ground between consecutive legs. A single leg waits 0."""
        return sum(after.depart - before.arrive for before, after in pairwise(self.legs))


def check_duty(duty_id: str, leg_ids: Sequence[str], legs: Mapping[str, Leg]) -> DutyCheck:
    """Check one proposed duty against the current times and list every rule it breaks."""
    flown = tuple(legs[leg_id] for leg_id in leg_ids)
    found: list[Violation] = []

    if not 1 <= len(flown) <= MAX_LEGS:
        found.append(Violation("leg-count", f"has {len(flown)} legs; a duty has 1 to {MAX_LEGS}"))

    repeated = sorted({leg.id for leg in flown if leg_ids.count(leg.id) > 1})
    if repeated:
        found.append(Violation("repeated-leg", f"lists {', '.join(repeated)} more than once"))

    for before, after in pairwise(flown):
        if before.destination != after.origin:
            found.append(
                Violation(
                    "same-station",
                    f"has {before.id} landing at {before.destination} "
                    f"but {after.id} leaving from {after.origin}",
                )
            )
        gap = after.depart - before.arrive
        if gap < MIN_CONNECTION:
            if gap < 0:
                timing = (
                    f"{after.id} departs (minute {after.depart}) {-gap} min before "
                    f"{before.id} arrives (minute {before.arrive})"
                )
            else:
                timing = (
                    f"{before.id} arrives at minute {before.arrive} and {after.id} departs "
                    f"at minute {after.depart}, {gap} min later"
                )
            found.append(
                Violation(
                    "min-connection",
                    f"has too short a connection: {timing}; at least {MIN_CONNECTION} min needed",
                )
            )

    if flown:
        first, last = flown[0], flown[-1]
        span = last.arrive - first.depart
        if span > MAX_DUTY_SPAN:
            found.append(
                Violation(
                    "max-duty-span",
                    f"lasts {span} min, from {first.id} departing at minute {first.depart} "
                    f"to {last.id} arriving at minute {last.arrive}; "
                    f"the limit is {MAX_DUTY_SPAN}, so it is {span - MAX_DUTY_SPAN} min over",
                )
            )

    return DutyCheck(duty_id, flown, tuple(found))
