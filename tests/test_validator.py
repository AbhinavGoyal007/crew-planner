"""The validator accepts legal, honestly reported plans and rejects everything else (page 2)."""

import unittest

from crew_planner.validator import validate_named_plan, validate_output, validate_plan
from tests.support import all_snapshots, honest_plan, make_problem
from tests.test_replanning import DELAY_L3, brief

BASE_PLAN = {"snapshot": "base", "selected": ["P1", "P4"], "uncovered": [], "status": "COMPLETE"}


class Accepts(unittest.TestCase):
    def setUp(self):
        self.base, self.delayed = all_snapshots(brief(DELAY_L3))

    def test_the_brief_example_output(self):
        output = {
            "plans": [
                BASE_PLAN,
                {"snapshot": "delay-L3", "selected": ["P4", "P2"], "uncovered": ["L3"], "status": "PARTIAL"},
            ]
        }
        self.assertEqual(validate_output(output, brief(DELAY_L3)), [("base", []), ("delay-L3", [])])

    def test_a_legal_plan_that_is_not_the_best(self):
        # P2 + P4 is legal on the base timetable even though P1 + P4 covers more.
        self.assertEqual(validate_plan(honest_plan(self.base, ["P2", "P4"]), self.base), [])

    def test_doing_nothing_is_legal_but_partial(self):
        self.assertEqual(validate_plan(honest_plan(self.base, []), self.base), [])

    def test_an_empty_timetable_with_an_empty_plan_is_complete(self):
        (empty,) = all_snapshots(make_problem([]))
        plan = {"snapshot": "base", "selected": [], "uncovered": [], "status": "COMPLETE"}
        self.assertEqual(validate_plan(plan, empty), [])


class Rejects(unittest.TestCase):
    """Each case changes one thing about a good plan; the validator must say what is wrong."""

    def setUp(self):
        self.base, self.delayed = all_snapshots(brief(DELAY_L3))

    def assert_rejected(self, plan, expected, snapshot=None, crews=2):
        problems = validate_plan(plan, snapshot or self.base, crews)
        self.assertTrue(problems, "the plan should have been rejected")
        self.assertTrue(
            any(expected in problem for problem in problems), f"no problem mentions {expected!r}: {problems}"
        )

    def test_bad_plans(self):
        cases = {
            "wrong snapshot label": ({**BASE_PLAN, "snapshot": "delay-L3"}, "labelled 'delay-L3'"),
            "unknown duty": ({**BASE_PLAN, "selected": ["P1", "P9"]}, "Duty P9 is not one of"),
            "duty selected twice": (
                {**BASE_PLAN, "selected": ["P4", "P4"], "uncovered": ["L1", "L2", "L3"], "status": "PARTIAL"},
                "selected more than once",
            ),
            "more duties than crews": (
                {**BASE_PLAN, "selected": ["P2", "P4", "P9"], "uncovered": ["L3"], "status": "PARTIAL"},
                "only 2 crews",
            ),
            "overlapping duties": (
                {**BASE_PLAN, "selected": ["P1", "P3"], "uncovered": ["L4", "L5"], "status": "PARTIAL"},
                "Leg L2 is in both P1 and P3",
            ),
            "uncovered leg missing": ({**BASE_PLAN, "selected": ["P2", "P4"]}, "missing from uncovered"),
            "covered leg listed as uncovered": (
                {**BASE_PLAN, "uncovered": ["L1"], "status": "PARTIAL"},
                "but P1 flies it",
            ),
            "uncovered leg listed twice": (
                {**BASE_PLAN, "selected": ["P2", "P4"], "uncovered": ["L3", "L3"], "status": "PARTIAL"},
                "more than once",
            ),
            "unknown uncovered leg": (
                {**BASE_PLAN, "uncovered": ["L9"], "status": "PARTIAL"},
                "Uncovered leg L9 is not in the timetable",
            ),
            "COMPLETE with a leg uncovered": (
                {**BASE_PLAN, "selected": ["P2", "P4"], "uncovered": ["L3"]},
                "should be 'PARTIAL'",
            ),
            "PARTIAL with every leg covered": ({**BASE_PLAN, "status": "PARTIAL"}, "should be 'COMPLETE'"),
            "made-up status": ({**BASE_PLAN, "status": "DONE"}, "should be 'COMPLETE'"),
            "selected is not a list": ({**BASE_PLAN, "selected": "P1"}, "selected must be a list"),
            "uncovered is not a list": ({**BASE_PLAN, "uncovered": None}, "uncovered must be a list"),
            "missing field": ({"snapshot": "base", "selected": ["P1", "P4"]}, "missing uncovered, status"),
            "not an object": (["P1", "P4"], "must be a JSON object"),
        }
        for name, (plan, expected) in cases.items():
            with self.subTest(name):
                self.assert_rejected(plan, expected)

    def test_a_duty_that_is_illegal_in_this_timetable(self):
        plan = {"snapshot": "delay-L3", "selected": ["P1", "P4"], "uncovered": [], "status": "COMPLETE"}
        self.assert_rejected(plan, "Duty P1 is not legal: it lasts 95 min", snapshot=self.delayed)

    def test_the_crew_limit_follows_the_number_of_crews(self):
        self.assert_rejected(honest_plan(self.base, ["P1", "P4"]), "only 1 crews", crews=1)


DELAYED_PLAN = {"snapshot": "delay-L3", "selected": ["P2", "P4"], "uncovered": ["L3"], "status": "PARTIAL"}


class WholeOutput(unittest.TestCase):
    def test_a_missing_plan_is_reported_and_the_rest_still_checked_by_label(self):
        results = validate_output({"plans": [DELAYED_PLAN]}, brief(DELAY_L3))
        self.assertEqual(results[0][0], "plans")
        self.assertIn("in this order: base, delay-L3. Found: delay-L3.", results[0][1][0])
        self.assertEqual(results[1], ("delay-L3", []))  # the plan itself is fine

    def test_plans_in_the_wrong_order_are_rejected(self):
        results = validate_output({"plans": [DELAYED_PLAN, BASE_PLAN]}, brief(DELAY_L3))
        self.assertEqual(results[0][0], "plans")
        self.assertEqual(results[1:], [("delay-L3", []), ("base", [])])

    def test_a_plan_for_an_unknown_timetable(self):
        results = validate_output(
            {"plans": [BASE_PLAN, {**DELAYED_PLAN, "snapshot": "late"}]}, brief(DELAY_L3)
        )
        self.assertIn("No timetable is named 'late'", results[-1][1][0])

    def test_output_without_a_plans_list(self):
        self.assertEqual(validate_output({"plan": []}, brief())[0][0], "plans")


class OnePlan(unittest.TestCase):
    def test_checked_against_the_timetable_its_label_names(self):
        self.assertEqual(validate_named_plan(DELAYED_PLAN, brief(DELAY_L3)), ("delay-L3", []))

    def test_checked_against_a_named_timetable(self):
        name, problems = validate_named_plan(BASE_PLAN, brief(DELAY_L3), "delay-L3")
        self.assertEqual(name, "delay-L3")
        self.assertTrue(any("labelled 'base'" in problem for problem in problems))
        self.assertTrue(any("Duty P1 is not legal" in problem for problem in problems))

    def test_an_unknown_timetable_name(self):
        self.assertIn("No timetable is named 'late'", validate_named_plan(BASE_PLAN, brief(), "late")[1][0])


if __name__ == "__main__":
    unittest.main()
