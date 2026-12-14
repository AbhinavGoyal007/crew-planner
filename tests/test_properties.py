"""Random inputs within the brief's limits, checked against an independent brute force.

The seed is fixed, so a failure reproduces exactly; the message names the seed to rerun.
"""

import json
import random
import unittest

from crew_planner.model import parse_problem
from crew_planner.planner import choose_plan, plan_day
from crew_planner.validator import validate_output
from tests.support import all_snapshots, brute_force_best, random_problem

CASES = 300


class AgainstBruteForce(unittest.TestCase):
    def test_the_planner_finds_the_best_plan_and_it_validates(self):
        for seed in range(CASES):
            data = random_problem(random.Random(seed))
            problem = parse_problem(data)
            output = plan_day(problem)
            context = f"seed {seed}: {json.dumps(data)}"

            self.assertTrue(all(not problems for _, problems in validate_output(output, problem)), context)
            for snapshot in all_snapshots(problem):
                best = choose_plan(snapshot)
                self.assertEqual(
                    (best.legs_covered, best.crews, best.waiting),
                    brute_force_best(snapshot),
                    f"{context}, snapshot {snapshot.name}",
                )

    def test_the_same_input_always_gives_the_same_output(self):
        for seed in range(50):
            data = random_problem(random.Random(seed))
            self.assertEqual(plan_day(parse_problem(data)), plan_day(parse_problem(data)), f"seed {seed}")


if __name__ == "__main__":
    unittest.main()
