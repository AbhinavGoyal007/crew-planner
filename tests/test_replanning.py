"""Re-planning after time changes (brief 1c) and validating every result (brief 1d)."""

import unittest
from unittest import mock

from crew_planner.planner import CandidatePlan, PlanRejected, plan_day
from tests.support import all_snapshots, make_problem

BRIEF_LEGS = [
    ("L1", "A", "B", 0, 20),
    ("L2", "B", "C", 35, 55),
    ("L3", "C", "D", 70, 90),
    ("L4", "X", "Y", 8, 30),
    ("L5", "Y", "Z", 45, 65),
]
BRIEF_DUTIES = {"P1": ["L1", "L2", "L3"], "P2": ["L1", "L2"], "P3": ["L2", "L3"], "P4": ["L4", "L5"]}
DELAY_L3 = ("delay-L3", "L3", 70, 95)


def brief(*updates):
    return make_problem(BRIEF_LEGS, BRIEF_DUTIES, updates)


class Replanning(unittest.TestCase):
    def test_the_brief_example(self):
        plans = plan_day(brief(DELAY_L3))["plans"]
        self.assertEqual([plan["snapshot"] for plan in plans], ["base", "delay-L3"])
        self.assertEqual(set(plans[0]["selected"]), {"P1", "P4"})
        self.assertEqual(plans[0]["status"], "COMPLETE")
        # P2 + P4 and P3 + P4 tie on every rule in the brief; either is acceptable.
        self.assertIn(set(plans[1]["selected"]), [{"P2", "P4"}, {"P3", "P4"}])
        self.assertEqual(plans[1]["uncovered"], ["L3"])
        self.assertEqual(plans[1]["status"], "PARTIAL")

    def test_updates_accumulate(self):
        # The second update stretches P4 past 90 minutes. If the first update were forgotten,
        # P1 would be legal again and cover three legs; with both, the best is P2 alone.
        problem = brief(DELAY_L3, ("delay-L5", "L5", 46, 99))
        last = all_snapshots(problem)[-1]
        self.assertEqual((last.legs["L3"].arrive, last.legs["L5"].arrive), (95, 99))

        plans = plan_day(problem)["plans"]
        self.assertEqual(plans[2]["selected"], ["P2"])  # ties with P3; keeps the duty from before
        self.assertEqual(plans[2]["uncovered"], ["L3", "L4", "L5"])

    def test_a_later_update_can_make_a_duty_legal_again(self):
        plans = plan_day(brief(DELAY_L3, ("back-on-time", "L3", 70, 90)))["plans"]
        self.assertEqual(
            [set(plan["selected"]) for plan in plans], [{"P1", "P4"}, {"P2", "P4"}, {"P1", "P4"}]
        )

    def test_a_change_to_a_leg_in_no_duty_leaves_the_plan_alone(self):
        problem = make_problem(
            BRIEF_LEGS + [("L6", "Q", "R", 0, 30)], BRIEF_DUTIES, [("L6-late", "L6", 50, 80)]
        )
        plans = plan_day(problem)["plans"]
        self.assertEqual(plans[0]["selected"], plans[1]["selected"])
        self.assertEqual(plans[1]["uncovered"], ["L6"])

    def test_there_is_one_plan_per_snapshot_in_input_order(self):
        updates = [("z-last-alphabetically", "L1", 0, 21), ("a-first", "L2", 35, 56), ("m", "L4", 8, 31)]
        plans = plan_day(brief(*updates))["plans"]
        self.assertEqual(
            [plan["snapshot"] for plan in plans], ["base", "z-last-alphabetically", "a-first", "m"]
        )

    def test_planning_does_not_change_the_input(self):
        problem = brief(DELAY_L3)
        plan_day(problem)
        self.assertEqual(problem.legs["L3"].arrive, 90)


class ValidationBeforeReturning(unittest.TestCase):
    def test_a_plan_from_before_an_update_becomes_invalid(self):
        from crew_planner.validator import validate_plan

        base, delayed = all_snapshots(brief(DELAY_L3))
        plan = {"snapshot": "base", "selected": ["P1", "P4"], "uncovered": [], "status": "COMPLETE"}
        self.assertEqual(validate_plan(plan, base), [])

        problems = validate_plan({**plan, "snapshot": "delay-L3"}, delayed)
        self.assertEqual(len(problems), 1)
        self.assertIn("Duty P1 is not legal: it lasts 95 min", problems[0])

    def test_the_planner_refuses_to_return_a_plan_its_validator_rejects(self):
        # Simulate a bug in the search: it returns two duties that share L1 and L2.
        broken = CandidatePlan(duties=("P1", "P2"), legs_covered=5, waiting=45, kept=0, positions=(0, 1))
        with (
            mock.patch("crew_planner.planner.choose_plan", return_value=broken),
            self.assertRaises(PlanRejected) as raised,
        ):
            plan_day(brief())
        self.assertIn("Leg L1 is in both P1 and P2", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
