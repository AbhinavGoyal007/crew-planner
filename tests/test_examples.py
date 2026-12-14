"""Every example in examples/ produces its expected output, and the validator accepts it."""

import json
import unittest
from pathlib import Path

from crew_planner.model import load_problem
from crew_planner.planner import plan_day
from crew_planner.rules import check_duty
from crew_planner.validator import validate_output
from tests.support import all_snapshots

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def as_sets(output):
    """Order inside selected and uncovered is free (page 2), so compare them as sets."""
    return [
        (plan["snapshot"], set(plan["selected"]), set(plan["uncovered"]), plan["status"])
        for plan in output["plans"]
    ]


class Examples(unittest.TestCase):
    def test_each_example_matches_its_expected_output(self):
        folders = sorted(path.parent for path in EXAMPLES.glob("*/expected.json"))
        self.assertTrue(folders, "no examples found")
        for folder in folders:
            with self.subTest(folder.name):
                problem = load_problem(str(folder / "input.json"))
                expected = json.loads((folder / "expected.json").read_text())
                self.assertEqual(as_sets(plan_day(problem)), as_sets(expected))
                self.assertTrue(all(not problems for _, problems in validate_output(expected, problem)))


class DecisionsExample(unittest.TestCase):
    """The example in DECISIONS.md, question b: one time change switches the best plan."""

    def setUp(self):
        self.problem = load_problem(str(EXAMPLES / "decisions" / "input.json"))
        self.plans = plan_day(self.problem)["plans"]

    def test_the_chosen_duties_before_and_after_the_change(self):
        self.assertEqual(self.plans[0]["selected"], ["D1"])
        self.assertEqual(sorted(self.plans[1]["selected"]), ["D2", "D3"])
        self.assertEqual([plan["status"] for plan in self.plans], ["COMPLETE", "COMPLETE"])

    def test_the_rule_that_forces_the_switch(self):
        base, after = all_snapshots(self.problem)
        legs = self.problem.proposals["D1"]
        self.assertTrue(check_duty("D1", legs, base.legs).legal)
        violations = check_duty("D1", legs, after.legs).violations
        self.assertEqual([violation.rule for violation in violations], ["min-connection"])
        # F2 now arrives at 65 and F3 still leaves at 75: a 10-minute connection.
        self.assertEqual(after.legs["F3"].depart - after.legs["F2"].arrive, 10)


if __name__ == "__main__":
    unittest.main()
