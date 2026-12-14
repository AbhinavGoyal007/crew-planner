"""Cross-check: an optional CP-SAT model agrees with the exhaustive search.

Skipped unless OR-Tools is installed (pip install ortools). The core needs no packages.
"""

import importlib.util
import random
import unittest

from crew_planner.model import parse_problem
from crew_planner.planner import choose_plan, rank_plans
from tests.support import all_snapshots, random_problem

HAVE_ORTOOLS = importlib.util.find_spec("ortools") is not None


@unittest.skipUnless(HAVE_ORTOOLS, "ortools is not installed; the cross-check is optional")
class CpSatAgrees(unittest.TestCase):
    def test_cpsat_scores_the_same_as_the_exhaustive_search(self):
        from crew_planner.cpsat import solve_cpsat

        for seed in range(100):
            problem = parse_problem(random_problem(random.Random(seed)))
            for snapshot in all_snapshots(problem):
                best = choose_plan(snapshot)
                duties = set(solve_cpsat(snapshot))
                # CP-SAT may pick a different plan that ties on the brief's three rules.
                match = next(plan for plan in rank_plans(snapshot) if set(plan.duties) == duties)
                self.assertEqual(
                    (match.legs_covered, match.crews, match.waiting),
                    (best.legs_covered, best.crews, best.waiting),
                    f"seed {seed}, snapshot {snapshot.name}",
                )


if __name__ == "__main__":
    unittest.main()
