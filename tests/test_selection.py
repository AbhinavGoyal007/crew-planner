"""Choosing the best combination (brief 1b)."""

import unittest

from crew_planner.planner import choose_plan, plan_day
from tests.support import all_snapshots, greedy_longest_first, make_problem


def selected(problem, crews=2, snapshot=0) -> list[str]:
    return plan_day(problem, crews)["plans"][snapshot]["selected"]


class MostLegsFirst(unittest.TestCase):
    def test_choosing_the_longest_duty_first_loses_coverage(self):
        # D1 is the longest duty, but it shares L1 with D2 and L3 with D3, so taking it first
        # leaves the second crew nothing to fly. D2 and D3 together cover four legs.
        problem = make_problem(
            [
                ("L1", "A", "B", 0, 20),
                ("L2", "B", "C", 35, 55),
                ("L3", "C", "D", 70, 90),
                ("L4", "B", "E", 40, 60),
                ("L5", "D", "F", 105, 125),
            ],
            {"D1": ["L1", "L2", "L3"], "D2": ["L1", "L4"], "D3": ["L3", "L5"]},
        )
        base = all_snapshots(problem)[0]
        self.assertEqual(greedy_longest_first(base), ["D1"])  # the shortcut covers 3 legs

        plan = plan_day(problem)["plans"][0]
        self.assertEqual(sorted(plan["selected"]), ["D2", "D3"])
        self.assertEqual(plan["uncovered"], ["L2"])
        self.assertEqual(choose_plan(base).legs_covered, 4)

    def test_an_illegal_duty_is_never_chosen_even_if_it_covers_more(self):
        problem = make_problem(
            [("L1", "A", "B", 0, 20), ("L2", "B", "C", 30, 50), ("L3", "X", "Y", 0, 20)],
            {"LONG": ["L1", "L2"], "SHORT": ["L1"]},  # LONG has a 10-minute connection
        )
        self.assertEqual(selected(problem), ["SHORT"])

    def test_a_leg_is_flown_only_once(self):
        problem = make_problem(
            [("L1", "A", "B", 0, 20), ("L2", "B", "C", 35, 55), ("L3", "C", "D", 70, 85)],
            {"D1": ["L1", "L2"], "D2": ["L2", "L3"], "D3": ["L3"]},
        )
        # D1 + D2 would claim four legs by counting L2 twice; D1 + D3 really covers three.
        self.assertEqual(selected(problem), ["D1", "D3"])

    def test_two_crews_fly_at_most_two_duties(self):
        problem = make_problem(
            [("L1", "A", "B", 0, 20), ("L2", "C", "D", 0, 20), ("L3", "E", "F", 0, 20)],
            {"D1": ["L1"], "D2": ["L2"], "D3": ["L3"]},
        )
        plan = plan_day(problem)["plans"][0]
        self.assertEqual(len(plan["selected"]), 2)
        self.assertEqual(plan["status"], "PARTIAL")
        self.assertEqual(len(plan["uncovered"]), 1)

        three_crews = plan_day(problem, crews=3)["plans"][0]
        self.assertEqual(three_crews["status"], "COMPLETE")


class TieBreaks(unittest.TestCase):
    def test_on_equal_legs_fewer_crews_win(self):
        problem = make_problem(
            [("F1", "A", "B", 0, 25), ("F2", "B", "C", 40, 60), ("F3", "C", "A", 75, 88)],
            {"PAIR": ["F1", "F2"], "SINGLE": ["F3"], "ALL": ["F1", "F2", "F3"]},
        )
        self.assertEqual(selected(problem), ["ALL"])

    def test_on_equal_legs_and_crews_less_waiting_wins(self):
        problem = make_problem(
            [("L1", "A", "B", 0, 20), ("L2", "B", "C", 35, 50), ("L3", "B", "D", 50, 70)],
            {"SLOW": ["L1", "L3"], "QUICK": ["L1", "L2"]},  # waits 30 and 15 minutes
        )
        self.assertEqual(selected(problem), ["QUICK"])

    def test_a_full_tie_keeps_the_duty_the_crews_already_have(self):
        # In base, D1 has a 14-minute connection, so D2 is chosen. The update makes D1 legal with
        # the same waiting as D2. Both now tie on the brief's rules; the plan keeps D2.
        problem = make_problem(
            [("L1", "A", "B", 0, 20), ("L2", "B", "C", 34, 50), ("L3", "B", "D", 36, 60)],
            {"D1": ["L1", "L2"], "D2": ["L1", "L3"]},
            [("L2-moved", "L2", 36, 52)],
        )
        plans = plan_day(problem)["plans"]
        self.assertEqual([plan["selected"] for plan in plans], [["D2"], ["D2"]])

    def test_a_remaining_tie_goes_to_the_duty_listed_first(self):
        problem = make_problem([("L1", "A", "B", 0, 20)], {"SECOND": ["L1"], "FIRST": ["L1"]})
        self.assertEqual(selected(problem), ["SECOND"])  # proposal order, not alphabetical


class EdgeCases(unittest.TestCase):
    def test_an_empty_timetable_is_complete(self):
        plan = plan_day(make_problem([]))["plans"][0]
        self.assertEqual(plan, {"snapshot": "base", "selected": [], "uncovered": [], "status": "COMPLETE"})

    def test_legs_without_any_proposal_are_all_uncovered(self):
        plan = plan_day(make_problem([("L1", "A", "B", 0, 20), ("L2", "B", "C", 40, 60)]))["plans"][0]
        self.assertEqual(plan["selected"], [])
        self.assertEqual(plan["uncovered"], ["L1", "L2"])
        self.assertEqual(plan["status"], "PARTIAL")

    def test_when_no_duty_is_legal_the_plan_is_empty(self):
        problem = make_problem([("L1", "A", "B", 0, 100)], {"D1": ["L1"]})
        self.assertEqual(plan_day(problem)["plans"][0]["selected"], [])

    def test_the_order_of_legs_in_the_input_does_not_change_the_choice(self):
        legs = [
            ("L1", "A", "B", 0, 20),
            ("L2", "B", "C", 35, 55),
            ("L3", "C", "D", 70, 90),
            ("L4", "X", "Y", 8, 30),
            ("L5", "Y", "Z", 45, 65),
        ]
        proposals = {"P1": ["L1", "L2", "L3"], "P2": ["L1", "L2"], "P3": ["L2", "L3"], "P4": ["L4", "L5"]}
        forward = selected(make_problem(legs, proposals))
        backward = selected(make_problem(list(reversed(legs)), proposals))
        self.assertEqual(forward, backward)


if __name__ == "__main__":
    unittest.main()
