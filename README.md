# Crew planner

Chooses which proposed duties two crews should fly, re-plans after each time change, and checks
every plan with a separate validator before returning it. Polaris Aviation, Backend Engineer
assignment ("Plan a day with two crews").

Python 3.10 or newer. Standard library only: nothing to install.

## Run it

From this folder (on Windows, use `py` in place of `python3`):

```bash
python3 -m crew_planner plan examples/brief/input.json
```

```bash
python3 -m unittest
```

`python3 -m pytest` also works if you have pytest installed. Use `-` in place of a file name
to read standard input.

The planner prints the format on page 2 of the brief:

```json
{"plans": [
  {"snapshot": "base", "selected": ["P1", "P4"], "uncovered": [], "status": "COMPLETE"},
  {"snapshot": "delay-L3", "selected": ["P2", "P4"], "uncovered": ["L3"], "status": "PARTIAL"}
]}
```

Two more commands use the same code:

```bash
python3 -m crew_planner explain examples/brief/input.json
```

```bash
python3 -m crew_planner validate examples/brief/input.json examples/brief/expected.json
```

`explain` is for the planner who has to act on a delay. It shows each duty's check, what the
update broke, what changed in the plan, and the rule that separates the chosen plan from the
next best one:

```
== delay-L3: L3 now departs 70 and arrives 95 (was 70-90) ==
Duties
  P1  L1 > L2 > L3  0-95   span 95  wait 30  NOT LEGAL
      max-duty-span: lasts 95 min, from L1 departing at minute 0 to L3 arriving at minute 95; the limit is 90, so it is 5 min over
  P2  L1 > L2       0-55   span 55  wait 15  legal
  P3  L2 > L3       35-95  span 60  wait 15  legal
  P4  L4 > L5       8-65   span 57  wait 15  legal
What changed
  L3 is in P1, P3.
  P1 is no longer legal (max-duty-span).
Chosen: P2 + P4
  4 of 5 legs, 2 crews, 30 min waiting -> PARTIAL, uncovered: L3
  Against the previous plan: keep P4; drop P1; add P2.
  Compared 6 possible plans. Next best, P3 + P4, ties on every rule in the brief; the chosen plan's duties come first in the proposals.
```

`validate` accepts or rejects plans from any source: a whole output file (`{"plans": [...]}`)
or a single plan object. A single plan is checked against the timetable its label names, or the
one given with `--snapshot NAME`. It exits with 0 when every plan is accepted, 1 when one is
rejected, and 2 when the input can't be read. Each command takes `--crews N` (default 2).

## How it works

| Step | Where |
|---|---|
| Read the input and stop with a plain message if it can't be read safely | `model.parse_problem` |
| Build the timetables: base, then each update applied on top of the last | `model.snapshots` |
| Check each proposed duty against the current times | `rules.check_duty` |
| List every plan the crews could fly and rank them | `planner.rank_plans`, `planner.choose_plan` |
| Validate the chosen plan before returning it | `validator.validate_plan`, called from `planner.plan_day` |
| Describe the decisions in plain words | `explain.explain_day` |

### Duty rules

Each rule has a code (used in messages and tests) and the sentence of the brief it comes from.

| Code | Rule | Source |
|---|---|---|
| `leg-count` | a duty has 1 to 3 legs | brief 1 |
| `repeated-leg` | a duty lists each leg once | brief page 2 |
| `same-station` | consecutive legs meet at the same station | brief 1a |
| `min-connection` | at least 15 minutes from an arrival to the next departure | brief 1a |
| `max-duty-span` | at most 90 minutes from first departure to final arrival, waits included, single legs too | brief 1a |

A duty is used exactly as listed: legs are flown in the listed order, and no duty is trimmed or
reordered. A duty's waiting is the sum of its gaps between legs; a single leg waits 0.

### Ranking

Plans are compared on the brief's three rules, in order: most legs covered, then fewest crews,
then least total waiting. The brief accepts any plan that ties on all three. To give the same
answer every run, two more keys settle those ties:

1. keep as many of the previous timetable's duties as possible, so no crew is moved without a
   reason;
2. then prefer duties listed earlier in the proposals.

`selected` lists duties in proposal order. `uncovered` lists legs in input order.

### Validator

`validate_plan(plan, snapshot)` takes one plan and the timetable to check it against, and
returns a list of problems in plain words. An empty list means the plan is accepted. It checks:

* the snapshot label
* that every duty ID is known and listed once
* the crew limit
* that no leg is in two duties
* each duty's legality against this snapshot's times
* that `uncovered` holds every unflown leg exactly once and nothing else
* that `status` is `COMPLETE` exactly when nothing is uncovered (an empty timetable counts as
  complete)

It checks feasibility and reporting only, so a legal plan passes even when a better one exists.
It never calls the search. If the planner ever builds a plan the validator rejects, `plan_day`
raises `PlanRejected` rather than return it.

`validate_output(output, problem)` checks a whole output: one plan per timetable, in input
order, each against the timetable its label names. A missing or stray plan is reported once and
does not make the plans after it look wrong.

## Tests

66 tests (one is skipped unless OR-Tools is installed) run in about two seconds.

| The brief asks for | Test |
|---|---|
| an exact boundary | `tests/test_rules.py`: 15-minute connection legal and 14 not; 90-minute duty legal and 91 not; the same for a single leg |
| a case where taking the longest duty first loses coverage | `tests/test_selection.py`: `test_choosing_the_longest_duty_first_loses_coverage` |
| a plan that becomes invalid after an update | `tests/test_replanning.py`: `test_a_plan_from_before_an_update_becomes_invalid` |
| the changed-time example in DECISIONS.md | `tests/test_examples.py`: `DecisionsExample` |

Other tests cover:

* tie-breaks, an empty timetable, legs that no duty uses, and legs given in any order
* updates that accumulate, and a duty that becomes legal again
* a validator check for each kind of bad plan, and the planner refusing a plan its validator rejects
* the command line, including bad input
* 300 random timetables within the brief's limits, compared with a brute force over every
  subset of duties. The brute force shares only the duty rules with the planner, and those
  rules are tested on their own at every boundary.

The random inputs use a fixed seed, so a failure always reproduces. Its message names the seed.

To check the tests themselves, `python3 -m tools.mutation_check` breaks the code in 15 small,
plausible ways, one at a time: off-by-one limits, a swapped ranking order, updates that don't
accumulate, a skipped validator check, and so on. It runs the suite against each. All 15 are
caught.

## Assumptions

Where the brief leaves room, the code assumes the following:

* Times are minutes from midnight on one day. There is no wrap past midnight.
* Crews are interchangeable and may start anywhere. Nothing links one crew's duty to another's.
* The program stops with a plain message and exit code 2 only when it can't read the input
  safely: bad JSON, a wrong type (such as a time that is not a whole number), an unknown leg, a
  repeated ID or update name, or an arrival not after its departure. A UTF-8 byte-order mark is
  fine.
* A proposed duty with no legs, more than three legs, or a repeated leg is a rule problem
  instead. It is marked not legal and never chosen, and the rest of the day is still planned.
* Times outside 0 to 1440 are accepted, because no rule depends on them.
* A missing `legs`, `proposals` or `updates` key is treated as empty.

## Layout

```
crew_planner/
  model.py       input, snapshots, input checks
  rules.py       duty rules with their sources
  planner.py     ranking, choice, re-planning
  validator.py   plan and whole-output checks
  explain.py     plain-language report
  cpsat.py       optional CP-SAT model of the same choice
  __main__.py    command line
tests/           unittest tests (pytest runs them too)
examples/        brief/ (the supplied example) and decisions/ (the example in DECISIONS.md)
tools/           compare_strategies.py, mutation_check.py
```

## Optional extras

**CP-SAT cross-check.** `crew_planner/cpsat.py` writes the same choice as an OR-Tools CP-SAT
model. It has one Boolean per legal duty, an at-most-one constraint per leg, a crew limit, and
the three rules combined into one weighted objective. After `pip install ortools`,
`tests/test_cpsat.py` checks that it scores the same as the exhaustive search on 100 random
timetables. The planner itself never needs it.

**Comparing methods.** `tools/compare_strategies.py` runs the exhaustive search, "longest duty
first" and CP-SAT (if installed) on the same random timetables (seed 0). It compares coverage
and time. Results on one laptop (times vary from run to run):

| Command | Method | Snapshots with fewer legs than the best | Time per snapshot |
|---|---|---|---|
| `python3 -m tools.compare_strategies` (brief limits, 10,000 timetables, 32,725 snapshots) | exhaustive | 0 | about 0.07 ms |
| | longest duty first | 86 (0.3%) | about 0.02 ms |
| | CP-SAT | 0 | about 0.5 ms |
| `python3 -m tools.compare_strategies --instances 5 --legs 40 --duties 60 --updates 0 --crews 6` | exhaustive | 0 | about 1.5 s |
| | CP-SAT | 0 | about 0.4 s |

Exhaustive time grows quickly with crews and varies a lot between timetables of the same size.
