"""Duty rules (brief 1a), with a test on each side of every limit."""

import unittest

from crew_planner.planner import plan_day
from crew_planner.rules import RULES, DutyCheck, check_duty
from tests.support import make_problem


def check(legs, duty) -> DutyCheck:
    return check_duty("D", duty, make_problem(legs).legs)


def broken_rules(result: DutyCheck) -> list[str]:
    return [violation.rule for violation in result.violations]


class ConnectionRule(unittest.TestCase):
    def test_exactly_15_minutes_between_legs_is_legal(self):
        result = check([("L1", "A", "B", 0, 20), ("L2", "B", "C", 35, 55)], ["L1", "L2"])
        self.assertTrue(result.legal)
        self.assertEqual(result.waiting, 15)

    def test_14_minutes_between_legs_is_not(self):
        result = check([("L1", "A", "B", 0, 20), ("L2", "B", "C", 34, 55)], ["L1", "L2"])
        self.assertEqual(broken_rules(result), ["min-connection"])
        self.assertIn("14 min later", result.violations[0].message)

    def test_next_leg_leaving_before_the_last_one_lands_is_not_legal(self):
        result = check([("L1", "A", "B", 0, 20), ("L2", "B", "C", 10, 30)], ["L1", "L2"])
        self.assertEqual(broken_rules(result), ["min-connection"])
        self.assertIn("10 min before", result.violations[0].message)

    def test_each_connection_in_a_three_leg_duty_is_checked(self):
        legs = [("L1", "A", "B", 0, 10), ("L2", "B", "C", 25, 35), ("L3", "C", "D", 49, 60)]
        result = check(legs, ["L1", "L2", "L3"])
        self.assertEqual(broken_rules(result), ["min-connection"])
        self.assertIn("L2 arrives at minute 35 and L3 departs at minute 49", result.violations[0].message)


class StationRule(unittest.TestCase):
    def test_consecutive_legs_must_meet_at_the_same_station(self):
        result = check([("L1", "A", "B", 0, 20), ("L2", "C", "D", 40, 60)], ["L1", "L2"])
        self.assertEqual(broken_rules(result), ["same-station"])

    def test_legs_listed_out_of_flying_order_are_not_legal(self):
        # Duties are used exactly as listed, so L2 then L1 is a different (and broken) duty.
        result = check([("L1", "A", "B", 0, 20), ("L2", "B", "C", 35, 55)], ["L2", "L1"])
        self.assertEqual(broken_rules(result), ["same-station", "min-connection"])


class DutySpanRule(unittest.TestCase):
    def test_exactly_90_minutes_is_legal(self):
        legs = [("L1", "A", "B", 0, 20), ("L2", "B", "C", 35, 55), ("L3", "C", "D", 70, 90)]
        result = check(legs, ["L1", "L2", "L3"])
        self.assertTrue(result.legal)
        self.assertEqual(result.span, 90)

    def test_91_minutes_is_not(self):
        legs = [("L1", "A", "B", 0, 20), ("L2", "B", "C", 35, 55), ("L3", "C", "D", 70, 91)]
        result = check(legs, ["L1", "L2", "L3"])
        self.assertEqual(broken_rules(result), ["max-duty-span"])
        self.assertIn("1 min over", result.violations[0].message)

    def test_waiting_counts_towards_the_limit(self):
        # Brief's delay: both connections still allow 15 minutes, but the duty now lasts 95.
        legs = [("L1", "A", "B", 0, 20), ("L2", "B", "C", 35, 55), ("L3", "C", "D", 70, 95)]
        result = check(legs, ["L1", "L2", "L3"])
        self.assertEqual(broken_rules(result), ["max-duty-span"])

    def test_a_single_leg_of_exactly_90_minutes_is_legal(self):
        self.assertTrue(check([("L1", "A", "B", 100, 190)], ["L1"]).legal)

    def test_a_single_leg_of_91_minutes_is_not(self):
        result = check([("L1", "A", "B", 100, 191)], ["L1"])
        self.assertEqual(broken_rules(result), ["max-duty-span"])


class LegCountRule(unittest.TestCase):
    def test_four_legs_are_not_a_duty_even_inside_the_time_limits(self):
        legs = [
            ("L1", "A", "B", 0, 5),
            ("L2", "B", "C", 20, 25),
            ("L3", "C", "D", 40, 45),
            ("L4", "D", "E", 60, 65),
        ]
        result = check(legs, ["L1", "L2", "L3", "L4"])
        self.assertEqual(broken_rules(result), ["leg-count"])

    def test_an_empty_duty_is_not_legal(self):
        self.assertEqual(broken_rules(check([("L1", "A", "B", 0, 20)], [])), ["leg-count"])


class RepeatedLegRule(unittest.TestCase):
    def test_a_duty_that_lists_a_leg_twice_is_not_legal(self):
        result = check([("L1", "A", "A", 0, 20)], ["L1", "L1"])
        self.assertIn("repeated-leg", broken_rules(result))

    def test_it_is_marked_not_legal_and_the_day_is_still_planned(self):
        problem = make_problem([("L1", "A", "A", 0, 20)], {"TWICE": ["L1", "L1"], "ONCE": ["L1"]})
        self.assertEqual(plan_day(problem)["plans"][0]["selected"], ["ONCE"])


class Reporting(unittest.TestCase):
    def test_every_broken_rule_is_reported_not_just_the_first(self):
        legs = [("L1", "A", "B", 0, 20), ("L2", "X", "C", 30, 100)]
        result = check(legs, ["L1", "L2"])
        self.assertEqual(broken_rules(result), ["same-station", "min-connection", "max-duty-span"])

    def test_every_rule_code_has_a_source_in_the_brief(self):
        for code, source in RULES.items():
            with self.subTest(code=code):
                self.assertTrue(source.startswith("Brief"))

    def test_waiting_is_the_sum_of_the_gaps(self):
        legs = [("L1", "A", "B", 0, 10), ("L2", "B", "C", 25, 35), ("L3", "C", "D", 55, 65)]
        result = check(legs, ["L1", "L2", "L3"])
        self.assertEqual((result.waiting, result.span), (15 + 20, 65))


if __name__ == "__main__":
    unittest.main()
