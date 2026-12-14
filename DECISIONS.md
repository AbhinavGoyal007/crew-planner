# Decisions

## a. How the code chooses between competing duties

The choice is made in `rank_plans` in `crew_planner/planner.py`. `choose_plan` takes the first
plan it returns, and the ordering is defined in `CandidatePlan.rank`.

- First every proposed duty is checked against the current times with `check_duty`
  (`crew_planner/rules.py`). Illegal duties are dropped.
- Then I list every group of 0, 1 or 2 legal duties with `itertools.combinations`, and skip any
  group where two duties share a leg.
- Each group gets a sort key `(-legs covered, crews, total waiting, ...)`. Python compares
  tuples left to right, so sorting follows the brief's order exactly: most legs first, then
  fewer crews, then less waiting.
- The brief accepts any plan that ties on those three. So that the answer is the same every
  run, I added two more keys: keep the duties the crews already had in the previous plan, then
  prefer duties listed earlier in the proposals.

Why it finds the best combination: nothing is guessed or pruned. Every feasible plan is scored
and compared, so a better plan can't be left out. With at most 12 duties and 2 crews there are
at most 1 + 12 + 66 = 79 groups per timetable, which takes well under a millisecond.

To check this, `tests/test_properties.py` compares the planner with a brute force over every
subset of duties on 300 random timetables, and the optional CP-SAT model (`tests/test_cpsat.py`)
gives the same scores on 100. Both share the duty rules with the planner, so those rules have
their own boundary tests in `tests/test_rules.py`.

It can't miss a better plan, but it gets slow as things grow, because the number of groups grows
like C(duties, crews). With 60 duties and 6 crews it took about 1.5 s per timetable, against
about 0.4 s for CP-SAT. At that size I would switch to the solver.

## b. One time change that switches the best plan

The input is `examples/decisions/input.json`. The test is `DecisionsExample` in
`tests/test_examples.py`.

| Leg | From | To | Depart | Arrive |
|---|---|---|---|---|
| F1 | A | B | 0 | 25 |
| F2 | B | C | 40 | 60 |
| F3 | C | A | 75 | 88 |

Duties: D1 = F1 → F2 → F3, D2 = F1 → F2, D3 = F3.

**Before:** D1 is legal. Both connections are exactly 15 minutes (F1 lands at 25 and F2 leaves
at 40; F2 lands at 60 and F3 leaves at 75). The duty runs from 0 to 88, inside the 90-minute
limit. D1 alone and D2 + D3 both cover all three legs, but D1 needs one crew instead of two, so
the planner picks **D1**.

**Change:** F2 lands 5 minutes late, at 65 instead of 60. Its departure stays at 40.

**After:** F3 still leaves at 75, so the F2 → F3 connection is now 10 minutes. That breaks the
15-minute minimum connection, and D1 is no longer legal. D2 is still fine: its connection is
still 15 minutes and it now runs from 0 to 65. The planner switches to **D2 + D3**. All three
legs are still covered, but it now takes two crews.

**Rule that forces the switch:** the 15-minute minimum connection (brief 1a). The 90-minute
limit isn't involved, because D1 still runs from 0 to 88.

In practice, the late arrival breaks the turnaround at C, so a second crew has to fly F3.

## c. A design choice, the alternative I set aside, and the test that guards it

**I chose to try every combination of legal duties instead of taking the longest duty first.**

The greedy approach is quicker to write and usually gives the same answer, but it can lose
legs. In `test_choosing_the_longest_duty_first_loses_coverage` (`tests/test_selection.py`), the
three-leg duty D1 shares L1 with D2 and L3 with D3. Greedy takes D1 first, and then nothing is
left for the second crew, so it covers 3 legs. D2 + D3 cover 4. On 10,000 random timetables,
greedy covered fewer legs in 0.3% of the snapshots. That is rare enough that a few hand-written
tests could miss it.

I also considered OR-Tools CP-SAT as the main method. At this size it was about 7 times slower
(about 0.5 ms against 0.07 ms per timetable) and adds a dependency. I kept it as an optional
cross-check in `crew_planner/cpsat.py`.

**Test that would catch a mistake:** `test_the_planner_finds_the_best_plan_and_it_validates` in
`tests/test_properties.py`. It builds 300 random timetables from a fixed seed. For every
snapshot it compares the planner's legs, crews and waiting with a brute force over all subsets
of duties. Two mistakes would make the planner return a worse plan on some timetable, and the
scores would no longer match:

- the enumeration skipping some groups
- the sort key putting the criteria in the wrong order

The failure message prints the seed and the input, so the case can be rerun exactly.
`tools/mutation_check.py` also swaps the key order on purpose, and this test catches it.
