"""Plan a day with two crews: choose proposed duties, re-plan after time changes, validate."""

import sys

if sys.version_info < (3, 10):  # noqa: UP036 - say so plainly instead of failing on an import
    raise ImportError(f"crew_planner needs Python 3.10 or newer; this is {sys.version.split()[0]}.")

# ruff: noqa: E402

from .model import BASE, CREWS, InputError, Problem, Snapshot, load_problem, parse_problem, snapshots
from .planner import PlanRejected, choose_plan, plan_day, rank_plans
from .rules import RULES, check_duty
from .validator import validate_output, validate_plan

__all__ = [
    "BASE",
    "CREWS",
    "RULES",
    "InputError",
    "PlanRejected",
    "Problem",
    "Snapshot",
    "check_duty",
    "choose_plan",
    "load_problem",
    "parse_problem",
    "plan_day",
    "rank_plans",
    "snapshots",
    "validate_output",
    "validate_plan",
]
