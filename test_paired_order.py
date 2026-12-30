"""Offline judge diagnostics. Standard library only, including the isolated CLI replay."""
import copy
import itertools
import json
from pathlib import Path
import subprocess
import sys
import unittest

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
from tools import paired_order as audit

DATA = BASE / "docs" / "paired_order"
PIN = "412e5c3d18d88bc33629d20e0be3bd2732b83ff521e00eccd712191a55d5e88b"


class TestReversal(unittest.TestCase):
    def setUp(self):
        self.plan = audit.load(DATA / "plan.json")
        self.votes = audit.load(DATA / "votes.json")
        self.rows = self.votes["rows"]

    def score(self):
        return audit.measure(self.plan, self.votes, PIN)

    def test_either_order_can_hide_turnover(self):
        result = self.score()
        stable, switched = [next(r for r in result["panels"] if r["case"] == case
                                 and r["question"] == "writing") for case in ("fixed", "changed")]
        for p in (stable, switched):
            self.assertEqual(p["reference_votes"], [2, 2])
            self.assertEqual(p["valid_votes"], [3, 3])
        self.assertIs(stable["equal_totals_with_switches"], False)
        self.assertIs(switched["equal_totals_with_switches"], True)
        self.assertEqual(stable["switch_bounds"], [0, 0])
        self.assertEqual(switched["switch_bounds"], [2, 2])
        self.rows.reverse()
        self.assertEqual(result, self.score())

    def test_every_complete_panel(self):
        # Independent oracle follows a label through the display swap, one person at a time.
        seen = set()
        for responses in itertools.product(("A", "B"), repeat=6):
            for slot, choice in zip(self.rows, responses):
                slot["choice"] = choice
            identities = [(a == "A", b == "B") for a, b in zip(responses[::2], responses[1::2])]
            switches = sum(a != b for a, b in identities)
            votes = [sum(col) for col in zip(*identities)]
            r = self.score()
            p = next(t for t in r["panels"] if t["case"] == "fixed" and t["question"] == "writing")
            self.assertEqual(p["reference_votes"], votes)
            self.assertEqual(p["switch_bounds"], [switches, switches])
            self.assertIs(p["equal_totals_with_switches"], votes[0] == votes[1] and switches > 0)
            rows = [t for t in r["rows"] if t["case"] == "fixed" and t["question"] == "writing"]
            for row, (a, b) in zip(rows, identities):
                if a != b:
                    expected = "position_A" if a else "position_B"
                else:
                    expected = "reference" if a else "alternative"
                self.assertEqual(row["pattern"], expected)
            with self.assertRaisesRegex(ValueError, "duplicate"):
                audit.measure(self.plan, dict(self.votes, rows=self.rows + [self.rows[0]]), PIN)
            seen.add(responses)
        self.assertEqual(len(seen), 64)

    def test_all_gap_completions(self):
        for x, y in itertools.product(("A", "B", "tie", "missing", "invalid"), repeat=2):
            self.rows[0]["choice"], self.rows[1]["choice"] = x, y
            p = next(t for t in self.score()["panels"] if t["case"] == "fixed" and
                     t["question"] == "writing")
            completions = [int(a == b) for a in (x if x in ("A", "B") else "AB")
                           for b in (y if y in ("A", "B") else "AB")]
            self.assertEqual(p["switch_bounds"], [min(completions), max(completions)])
            if len(completions) > 1:
                self.assertIsNone(p["equal_totals_with_switches"])

    def test_fixed_denominator(self):
        result = self.score()
        both = next(t for t in result["families"] if t["family"] == "f1" and t["question"] == "reading")
        self.assertEqual(both["planned"], 4)
        self.assertEqual(both["pairs"]["incomplete"], 4)
        self.assertEqual(both["gap_slots"], {"missing": 6, "tie": 1, "invalid": 1})
        self.rows.clear()
        empty = self.score()
        self.assertEqual(len(empty["rows"]), 12)
        self.assertEqual(len(empty["judges"]), 6)
        self.assertTrue(all(r["switch_bounds"] == [0, 2] for r in empty["judges"]))
        self.assertTrue(all(r["valid_votes"] == [0, 0] for r in empty["panels"]))

    def test_never_pool_separate_groups(self):
        self.plan["cases"][1]["group"] = "h"
        pin = self.votes["plan_sha256"] = audit.fingerprint(self.plan)
        r = audit.measure(self.plan, self.votes, pin)
        self.assertEqual(len(r["judges"]), 12)
        self.assertEqual(len(r["families"]), 8)
        self.assertTrue(all(t["planned"] == 1 for t in r["judges"]))

    def test_strict_slots(self):
        for k in ("judge", "question", "case", "order", "choice", "unexpected"):
            with self.subTest(k=k), self.assertRaises(ValueError):
                audit.measure(self.plan, dict(self.votes, rows=[dict(self.rows[0], **{k: "unknown"})]), PIN)
        with self.assertRaisesRegex(ValueError, "repeated"):
            json.loads('{"choice":"A","choice":"B"}', object_pairs_hook=audit.pairs_hook)

    def test_plan_and_envelope(self):
        for name in ("questions", "judges", "cases"):
            bad = copy.deepcopy(self.plan)
            bad[name].append(bad[name][0])
            with self.assertRaises(ValueError):
                audit.fingerprint(bad)
        self.plan["judges"][1]["family"] = "f3"
        with self.assertRaisesRegex(ValueError, "digest"):
            self.score()
        with self.assertRaisesRegex(ValueError, "another plan"):
            audit.measure(self.plan, self.votes, audit.fingerprint(self.plan))

    def test_cli(self):
        def cli(*args):
            return subprocess.run([sys.executable, "-I", "-B", "-S", str(BASE / "tools/quorum_independence.py"),
                                   "paired", str(DATA / "plan.json"), *args],
                                  text=True, encoding="utf-8", capture_output=True, timeout=15)
        self.assertEqual(json.loads(cli("--json").stdout), {"plan_sha256": PIN})
        flags = ("--pin", PIN, "--votes", str(DATA / "votes.json"))
        result = cli(*flags, "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), audit.load(DATA / "expected.json"))
        self.assertIn("equal totals with switches yes", cli(*flags).stdout)
        for bad in (("--pin", PIN), flags[2:], ("--pin", "0" * 64, *flags[2:])):
            failed = cli(*bad, "--json")
            self.assertEqual(failed.returncode, 2)
            self.assertEqual(failed.stdout, "")


if __name__ == "__main__":
    result = unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(TestReversal))
    passed = result.testsRun - len(result.errors) - len(result.failures)
    print("%d/%d passed" % (passed, result.testsRun))
    sys.exit(0 if result.wasSuccessful() and result.testsRun else 1)
