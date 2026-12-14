"""Check that the tests catch real mistakes by breaking the code on purpose, one way at a time.

    python3 -m tools.mutation_check

Each "mutant" below is one small, plausible bug. For each one, the script copies the project to
a temporary folder, applies the bug, runs the test suite, and reports whether the tests failed.
Every mutant should be caught. A survivor means some behaviour has no test.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# (what the bug does, file, exact text to replace, replacement)
MUTANTS = [
    (
        "a 15-minute connection counts as too short",
        "crew_planner/rules.py",
        "if gap < MIN_CONNECTION:",
        "if gap <= MIN_CONNECTION:",
    ),
    (
        "a 90-minute duty counts as too long",
        "crew_planner/rules.py",
        "if span > MAX_DUTY_SPAN:",
        "if span >= MAX_DUTY_SPAN:",
    ),
    (
        "legs need not meet at the same station",
        "crew_planner/rules.py",
        "if before.destination != after.origin:",
        "if False:",
    ),
    (
        "a duty may have any number of legs",
        "crew_planner/rules.py",
        "if not 1 <= len(flown) <= MAX_LEGS:",
        "if False:",
    ),
    (
        "fewer crews matters more than more legs",
        "crew_planner/planner.py",
        "return (-self.legs_covered, self.crews,",
        "return (self.crews, -self.legs_covered,",
    ),
    (
        "waiting time is ignored",
        "crew_planner/planner.py",
        "self.crews, self.waiting, -self.kept",
        "self.crews, 0, -self.kept",
    ),
    (
        "no preference for keeping the previous duties",
        "crew_planner/planner.py",
        "self.waiting, -self.kept, self.positions",
        "self.waiting, self.positions",
    ),
    (
        "two chosen duties may share a leg",
        "crew_planner/planner.py",
        "if len(leg_ids) != len(set(leg_ids)):",
        "if False:",
    ),
    (
        "more duties than crews may be chosen",
        "crew_planner/planner.py",
        "for size in range(min(crews, len(legal)) + 1):",
        "for size in range(len(legal) + 1):",
    ),
    (
        "the planner skips its validator",
        "crew_planner/planner.py",
        "        if problems:",
        "        if False:",
    ),
    (
        "each update starts again from the base times",
        "crew_planner/model.py",
        "        legs[update.leg] = replace(",
        "        legs = dict(problem.legs)\n        legs[update.leg] = replace(",
    ),
    (
        "the validator ignores shared legs",
        "crew_planner/validator.py",
        "            if leg_id in flown_by:",
        "            if False:",
    ),
    (
        "the validator ignores illegal duties",
        "crew_planner/validator.py",
        "check_duty(duty_id, snapshot.proposals[duty_id], snapshot.legs).violations:",
        "():",
    ),
    (
        "the validator ignores the crew limit",
        "crew_planner/validator.py",
        "if len(selected) > crews:",
        "if False:",
    ),
    (
        "the validator ignores a wrong status",
        "crew_planner/validator.py",
        'if plan["status"] != expected_status:',
        "if False:",
    ),
]


def main() -> int:
    survivors = 0
    for number, (bug, path, old, new) in enumerate(MUTANTS, start=1):
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder) / "project"
            shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns("__pycache__", ".*cache", ".git"))
            target = copy / path
            source = target.read_text(encoding="utf-8")
            if source.count(old) != 1:
                print(f"{number:2}. {bug}: could not apply (the code changed), fix MUTANTS")
                survivors += 1
                continue
            target.write_text(source.replace(old, new), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "unittest", "-q"],
                cwd=copy,
                capture_output=True,
                text=True,
                timeout=300,
            )
        caught = result.returncode != 0
        survivors += not caught
        print(f"{number:2}. {'caught  ' if caught else 'SURVIVED'} {bug}")
    print(f"\n{len(MUTANTS) - survivors} of {len(MUTANTS)} mutants caught.")
    return 1 if survivors else 0


if __name__ == "__main__":
    sys.exit(main())
