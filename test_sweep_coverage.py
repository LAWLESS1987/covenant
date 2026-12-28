"""Run the CI receipt check on a real small sweep and independent missing-evidence cases."""
import contextlib
import copy
import io
import json
import platform
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import covenant_one as one


class Coverage(unittest.TestCase):
    def setUp(self):
        # Import after discovery so a missing guard produces a failed check count.
        from tools import check_sweep_coverage as guard
        self.guard = guard
        # The fixture has one legacy suite that explicitly reports ALL PASS.
        permitted = patch.object(guard, "UNCOUNTED", {"quiet.py"}, create=True)
        permitted.start()
        self.addCleanup(permitted.stop)
        self.names = ["test_a124_chain_syncable.py", "numeric.py", "quiet.py", "curve.py"]
        self.rows = [{"suite": name, "state": state, "passed": passed, "failed": failed,
                      "returncode": 0, "zero_reason": reason, "invalid_count": False}
                     for name, state, passed, failed, reason in zip(
                         self.names, ["ok", "ok", "ok", "info"], [0, 2, None, None],
                         [0, 0, None, None], ["no_readable_blocks", None, None, None])]
        self.rows[2]["uncounted_pass"] = True
        self.data = {"schema": "covenant-one-results-v1", "git_head": "a" * 40, "exit_code": 0,
                     "python": platform.python_version(),
                     "mode": {"ci": True, "quick": False, "only": None, "repeat": 1},
                     "ci_run": ["11", "2", "test"], "platform": "Linux-fixture",
                     "suites": self.rows, "measured_nothing": self.names[:1],
                     "totals": {"checks_passed": 2, "checks_failed": 0,
                                "suites_unmeasured": 0, "suites_not_clean": 0}}

    def errors(self, data):
        return self.guard.errors(data, self.names, {"curve.py"}, "a" * 40, ["11", "2", "test"], "Linux")

    def test_named_exception_and_uncounted(self):
        self.assertEqual(self.errors(self.data), [])
        self.rows[0]["zero_reason"] = None
        self.assertTrue(self.errors(self.data))

    def test_count_does_not_mask_changed_identity(self):
        self.rows[0].update(passed=2, zero_reason=None)
        self.rows[1].update(passed=0, zero_reason="no_readable_blocks")
        self.data["measured_nothing"] = ["numeric.py"]
        self.assertTrue(self.errors(self.data))

    def test_lost_numeric_tally_cannot_become_uncounted(self):
        self.rows[1].update(passed=None, failed=None)
        self.data["totals"]["checks_passed"] = 0
        self.assertTrue(self.errors(self.data))
        self.rows[1].update(passed=2, failed=0)
        self.data["totals"]["checks_passed"] = 2
        self.assertFalse(self.errors(self.data))

    def test_stale_exception_and_unmeasured_fields(self):
        self.rows[0].update(passed=1, zero_reason=None)
        self.data["totals"]["checks_passed"] += 1
        self.data["measured_nothing"] = []
        self.assertFalse(self.errors(self.data))
        self.rows[0].update(zero_reason="no_readable_blocks")
        self.assertTrue(self.errors(self.data))
        self.rows[0].update(zero_reason=None)
        self.rows[1].update(passed=0, zero_reason="no_readable_blocks")
        self.data["measured_nothing"] = ["numeric.py"]
        self.data["totals"]["checks_passed"] = 1
        self.assertTrue(self.errors(self.data))

    def test_corrupt_counts(self):
        for bad in [True, False, "2", -1, 1.5, 0]:
            with self.subTest(bad=bad):
                self.rows[1]["passed"] = bad
                self.assertTrue(self.errors(self.data))
        self.rows[1].update(passed=2, failed=-1)
        self.assertTrue(self.errors(self.data))

    def test_missing_and_duplicate_rows(self):
        for rows in [[], self.rows[:1], self.rows[:-1] + [self.rows[1]], [None]]:
            self.assertTrue(self.errors(dict(self.data, suites=rows)))

    def test_stale_metadata_partial_runs_and_absent_tallies(self):
        for k, bad in [("git_head", "b" * 40), ("ci_run", ["11", "1", "test"]),
                       ("platform", "Windows-11"), ("exit_code", 1), ("schema", "unknown"),
                       ("measured_nothing", []), ("mode", dict(self.data["mode"], only=["numeric.py"])),
                       ("totals", {}), ("suites", None)]:
            self.assertTrue(self.errors(dict(self.data, **{k: bad})), k)
        for key in ["passed", "failed", "returncode", "state", "suite"]:
            data = copy.deepcopy(self.data)
            del data["suites"][2][key]
            self.assertTrue(self.errors(data), key)

    def test_all_exempt_or_info(self):
        d = dict(self.data, suites=self.rows[:1] + self.rows[-1:],
                 totals=dict(self.data["totals"], checks_passed=0))
        self.assertTrue(self.guard.errors(d, [self.names[0], "curve.py"], {"curve.py"},
                                         "a" * 40, ["11", "2", "test"], "Linux"))

    def test_wrong_platform(self):
        self.names[0] = self.rows[0]["suite"] = "test_a510_tower_service.py"
        self.data["measured_nothing"] = self.names[:1]
        self.rows[0]["zero_reason"] = "requires_linux"
        self.assertTrue(self.errors(self.data))
        self.data["platform"] = "Windows-11"
        self.assertFalse(self.guard.errors(self.data, self.names, {"curve.py"}, "a" * 40,
                                           ["11", "2", "test"], "Windows"))

    def test_bad_exit_and_unsupported_info(self):
        for bad in [{"returncode": 1}, {"returncode": None}, {"state": "info"},
                    {"state": "NOTRUN"}, {"failed": 1}]:
            record = copy.deepcopy(self.data)
            record["suites"][1].update(bad)
            self.assertTrue(self.errors(record))

    def test_unreadable_and_duplicate_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "run.json"
            for raw in [None, "{", "null", '{"exit_code":1,"exit_code":0}']:
                if raw is not None:
                    f = Path(tmp) / ("case%d.json" % len(raw))
                    f.write_text(raw, encoding="utf8")
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertNotEqual(self.guard.main([str(f)]), 0)

    def test_real_runner_and_lost_reason(self):
        from test_b_honest_sweep import child, run_sweep
        cases = [
            (self.names[0], "NOT MEASURED HERE. No node database with readable blocks was\n0/0 passed",
             "no_readable_blocks"),
            ("test_a129_bystanders.py", "NOT MEASURED. private/bystanders.txt is absent\n0/0 passed",
             "no_private_list"),
            ("test_tr1_tetsu_reflex.py", "TR1: Tetsu logs absent\nTR1 0/0 passed", "no_practice_logs")]
        for name, line, reason in cases:
            for text, expected in [(line, reason), ("0/0 passed", None)]:
                rc, _, report = run_sweep({name: child(text)})
                self.assertEqual(rc, 0)  # historical partial sweep preserved
                self.assertEqual(report["suites"][0]["zero_reason"], expected)
        self.assertIsNone(one._zero_reason("other.py", cases[0][1], False))
        self.assertIsNone(one._zero_reason("test_a510_tower_service.py", "0/0 passed, 2 skipped", False))
        self.assertEqual(one._zero_reason("test_a510_tower_service.py", "0/0 passed, 2 skipped", True),
                         "requires_linux")

    def test_quoted_and_negated_reasons_are_not_evidence(self):
        for suite, (reason, marker) in one.ZERO_EXCEPTIONS.items():
            for style in ["debug: %s", "%s was never printed"]:
                self.assertIsNone(one._zero_reason(suite, style % marker, True), reason)

    def test_runner_marks_partial_numeric_match(self):
        from test_b_honest_sweep import child, run_sweep
        for invalid, text in [(True, "-2/2 passed"), (True, "1.2/2 passed"),
                              (True, "RESULTS: -2 passed"), (False, "2/2 passed")]:
            _, _, report = run_sweep({"numeric.py": child(text)})
            self.rows[1] = report["suites"][0]
            self.assertEqual(bool(self.errors(self.data)), invalid, text)

    def test_wrong_python_lane(self):
        self.data["python"] = "0.0.0"
        self.assertTrue(self.errors(self.data))

    def test_bare_results_is_not_a_verdict(self):
        for value in [False, 1, None]:
            self.rows[2]["uncounted_pass"] = value
            self.assertTrue(self.errors(self.data))

    def test_runner_requires_affirmative_marker(self):
        from test_b_honest_sweep import child, run_sweep
        name = "test_vc1_verdict_cache.py"
        for line, expected in [("VC1: ALL INVARIANTS HELD", True), ("RESULTS:", False),
                               ("NO VC1: ALL INVARIANTS HELD", False),
                               ("VC1: ALL INVARIANTS HELD\nRESULTS: pending", False)]:
            _, _, report = run_sweep({name: child(line)})
            self.assertIs(report["suites"][0].get("uncounted_pass"), expected)

    def test_entrypoint_with_report(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(one, "SUITES", [(n, 20, "tests") for n in self.names]), \
                patch.object(one, "INFORMATIONAL", {"curve.py": "fixture"}), \
                patch.dict("os.environ", GITHUB_SHA="a" * 40, GITHUB_RUN_ID="11",
                           GITHUB_RUN_ATTEMPT="2", GITHUB_JOB="test"), \
                patch("platform.system", return_value="Linux"), contextlib.redirect_stdout(io.StringIO()):
            p = Path(tmp) / "sweep.json"
            p.write_text(json.dumps(self.data), encoding="utf8")
            self.assertEqual(self.guard.main([str(p)]), 0)
            q = Path(tmp) / "swapped.json"
            self.rows[1]["passed"] = 0
            q.write_text(json.dumps(self.data), encoding="utf8")
            self.assertNotEqual(self.guard.main([str(q)]), 0)
            self.assertEqual(self.guard.main([str(p)]), 0)


if __name__ == "__main__":
    res = unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(Coverage))
    bad = len(res.failures) + len(res.errors)
    print("Sweep coverage: %d/%d passed" % (res.testsRun - bad, res.testsRun))
    sys.exit(0 if res.wasSuccessful() and res.testsRun else 1)
