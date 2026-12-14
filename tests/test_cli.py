"""The command line, run the way the README says."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BRIEF = str(ROOT / "examples" / "brief" / "input.json")


def run(*args, stdin=None):
    return subprocess.run(
        [sys.executable, "-m", "crew_planner", *args],
        cwd=ROOT,
        input=stdin,
        capture_output=True,
        text=True,
        timeout=60,
    )


class CommandLine(unittest.TestCase):
    def test_plan_prints_the_brief_output(self):
        result = run("plan", BRIEF)
        self.assertEqual(result.returncode, 0, result.stderr)
        expected = json.loads((ROOT / "examples" / "brief" / "expected.json").read_text())
        self.assertEqual(json.loads(result.stdout), expected)

    def test_plan_reads_standard_input(self):
        result = run("plan", "-", stdin=Path(BRIEF).read_text())
        self.assertEqual(json.loads(result.stdout)["plans"][0]["selected"], ["P1", "P4"])

    def test_explain_says_why_p1_was_dropped(self):
        result = run("explain", BRIEF)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("P1 is no longer legal (max-duty-span)", result.stdout)
        self.assertIn("Chosen: P2 + P4", result.stdout)

    def test_validate_accepts_and_rejects(self):
        good = run("validate", BRIEF, str(ROOT / "examples" / "brief" / "expected.json"))
        self.assertEqual(good.returncode, 0, good.stdout)
        self.assertIn("delay-L3: ACCEPTED", good.stdout)

        base_plan = {"snapshot": "base", "selected": ["P1", "P4"], "uncovered": [], "status": "COMPLETE"}
        stale = {"plans": [base_plan, {**base_plan, "snapshot": "delay-L3"}]}  # P1 now lasts 95 min
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as file:
            json.dump(stale, file)
        try:
            bad = run("validate", BRIEF, file.name)
        finally:
            Path(file.name).unlink()
        self.assertEqual(bad.returncode, 1)
        self.assertIn("delay-L3: REJECTED", bad.stdout)

    def test_validate_one_plan(self):
        plan = '{"snapshot": "delay-L3", "selected": ["P2", "P4"], "uncovered": ["L3"], "status": "PARTIAL"}'
        result = run("validate", BRIEF, "-", stdin=plan)
        self.assertEqual((result.returncode, result.stdout), (0, "delay-L3: ACCEPTED\n"))

        against_base = run("validate", BRIEF, "-", "--snapshot", "base", stdin=plan)
        self.assertEqual(against_base.returncode, 1)
        self.assertIn("labelled 'delay-L3' but the timetable is 'base'", against_base.stdout)

    def test_a_file_with_a_byte_order_mark_is_read(self):
        with tempfile.NamedTemporaryFile("wb", suffix=".json", delete=False) as file:
            file.write(b"\xef\xbb\xbf" + Path(BRIEF).read_bytes())
        try:
            result = run("plan", file.name)
        finally:
            Path(file.name).unlink()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_bad_crew_count_gets_a_plain_message(self):
        result = run("plan", BRIEF, "--crews", "two")
        self.assertEqual(result.returncode, 2)
        self.assertIn("must be a whole number, not 'two'", result.stderr)

    def test_broken_input_gets_a_plain_message_and_exit_code_2(self):
        leg = '{"id": "L1", "origin": "A", "destination": "B", "depart": 50, "arrive": %d}'
        cases = {
            "not json": "{legs: [",
            "unknown leg": '{"legs": [], "proposals": {"P1": ["L9"]}}',
            "arrives before it departs": '{"legs": [%s]}' % (leg % 40),
            "duty ID twice": '{"legs": [], "proposals": {"P1": [], "P1": []}}',
            "update called base": '{"legs": [%s], "updates": [{"name": "base", "leg": "L1", "depart": 50, '
            '"arrive": 70}]}' % (leg % 60),
        }
        for name, text in cases.items():
            with self.subTest(name):
                result = run("plan", "-", stdin=text)
                self.assertEqual(result.returncode, 2)
                self.assertTrue(result.stderr.startswith("Input problem:"), result.stderr)
                self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
