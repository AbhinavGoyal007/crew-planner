"""Command line.

    python -m crew_planner plan INPUT.json             plans as JSON (the format on page 2)
    python -m crew_planner explain INPUT.json          the same decisions, in plain words
    python -m crew_planner validate INPUT.json PLANS.json   accept or reject plans

PLANS is either a whole output ({"plans": [...]}) or one plan object; one plan is checked
against the timetable its label names, or the one given with --snapshot. Either file may be
'-' to read standard input. Exit codes: 0 success, 1 a plan was rejected,
2 the input could not be read.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from .explain import explain_day
from .model import CREWS, InputError, load_problem, read_json
from .planner import plan_day
from .validator import validate_named_plan, validate_output


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        problem = load_problem(args.input)
        if args.command == "plan":
            print(format_plans(plan_day(problem, args.crews)))
            return 0
        if args.command == "explain":
            print(explain_day(problem, args.crews))
            return 0
        plans = read_json(args.plans)
        if isinstance(plans, dict) and "plans" in plans:
            results = validate_output(plans, problem, args.crews)
        else:
            results = [validate_named_plan(plans, problem, args.snapshot, args.crews)]
    except InputError as error:
        print(f"Input problem: {error}", file=sys.stderr)
        return 2

    rejected = False
    for label, problems in results:
        print(f"{label}: {'REJECTED' if problems else 'ACCEPTED'}")
        for problem_text in problems:
            print(f"  - {problem_text}")
        rejected = rejected or bool(problems)
    return 1 if rejected else 0


def format_plans(output: dict[str, list[dict[str, Any]]]) -> str:
    """JSON laid out like the example in the brief: one plan per line."""
    rows = ",\n".join(f"  {json.dumps(plan)}" for plan in output["plans"])
    return '{"plans": [\n' + rows + "\n]}"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m crew_planner",
        description="Choose which proposed duties two crews should fly, and re-plan after each time change.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, help_text: str) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=help_text, description=help_text)
        command.add_argument("input", help="input JSON file (legs, proposals, updates), or - for stdin")
        command.add_argument(
            "--crews", type=_crew_count, default=CREWS, help=f"number of crews (default {CREWS})"
        )
        return command

    add("plan", "Print the plan for the base timetable and after each update, as JSON.")
    add("explain", "Explain each plan in plain words: duty checks, what changed, and why.")
    validate = add("validate", "Accept or reject plans against the input's timetables.")
    validate.add_argument(
        "plans", help='a whole output ({"plans": [...]}) or one plan object, as a file or - for stdin'
    )
    validate.add_argument(
        "--snapshot", help="for one plan: the timetable to check it against (default: its own label)"
    )
    return parser


def _crew_count(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"must be a whole number, not {text!r}") from None
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


if __name__ == "__main__":
    sys.exit(main())
