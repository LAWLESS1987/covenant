#!/usr/bin/env python3
"""B. A sweep that can fail honestly (from PR 259, audit package B).

  (a) A red result with more than one cause names every cause, on the suite's line and in the verdict.
  (c) A failure is never read as a pass: "K failed" alone or beside a passing ratio, a non-zero exit after a passing
      tally, a failed verify_bundle.py, a failed sim_yield_safety.py.

Left out of 259 here: its (b), that a suite printing 0/0 fails the sweep, because A573 decided that such a suite is
named and not failed, and its test of a workflow change that is not made. The parts of run_all_tests.sh are RUN here
on small stand-in files; 259 read two of them as text.
"""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import covenant_one as runner

HERE = Path(__file__).resolve().parent
RUN_ALL = HERE / "run_all_tests.sh"


def child(line, code=0):
    return "print(%r, flush=True)\nraise SystemExit(%d)\n" % (line, code)


def run_sweep(scripts, *, inplace=None, gates=0, ci=True, timeout=15, extra_absent=False):
    names = list(scripts)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, script in scripts.items():
            if script is not None:
                (root / name).write_text(script, encoding="utf8")
        argv = ["covenant_one.py"] + (["--ci"] if ci else []) + ["--only", *names, "--out", "trial.txt"]
        stdout = io.StringIO()
        if extra_absent:
            cov = lambda say: (["missing_suite.py"], [], 0, [])
        else:
            cov = lambda say: ([], [], 0, [])
        ip_fn = (lambda say, transported: inplace) if inplace is not None else (lambda say, transported: [])
        with patch.multiple(
            runner,
            HERE=tmp,
            stage=lambda say: tmp,
            SUITES=[(n, timeout, "B") for n in names],
            INFORMATIONAL={},
            BUDGET_TOTAL_S=60,
            phase_identity=lambda say: None,
            phase_coverage=cov,
            phase_integrity=ip_fn,
            phase_gates=lambda say, again=False: gates,
            phase_live=lambda say: None,
            phase_actions=lambda say, args, gates=None: [],
        ), patch.object(sys, "argv", argv), contextlib.redirect_stdout(stdout):
            code = runner.main()
        text = (root / "trial.txt").read_text(encoding="utf8")
        data = json.loads((root / "trial.results.json").read_bytes())
    return code, text, data


def find_bash():
    """Git's own bash first on Windows: a plain `bash` there can be WSL's, which sees other paths."""
    for c in (r"C:\Program Files\Git\bin\bash.exe", shutil.which("bash")):
        if c and os.path.exists(c):
            return c
    return None


def shell_run(files, body):
    """Run lines of run_all_tests.sh in a folder holding only `files`; returns what it printed."""
    bash = find_bash()
    if bash is None:
        raise unittest.SkipTest("no bash here, so the shell runner was not measured")
    script = ("PY=%s\nTOTAL=0; FAILED=0; UNSCORED=0\nclean_test_dbs () { :; }\n%s\n"
              'echo "TOTAL=$TOTAL FAILED=$FAILED UNSCORED=$UNSCORED"\n') % (json.dumps(Path(sys.executable).as_posix()), body)
    with tempfile.TemporaryDirectory() as tmp:
        for name, source in files.items():
            (Path(tmp) / name).write_text(source, encoding="utf8")
        (Path(tmp) / "go.sh").write_text(script, encoding="utf8", newline="\n")
        p = subprocess.run([bash, "go.sh"], cwd=tmp, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=60)
    if p.returncode:
        raise AssertionError(p.stderr)
    return p.stdout


def lines_from(start, end):
    """The shell runner's own lines from the one that begins with `start` to the next that begins with `end`."""
    m = re.search(r"^%s.*?^%s[^\n]*" % (re.escape(start), re.escape(end)), RUN_ALL.read_text(encoding="utf8"), re.S | re.M)
    if not m:
        raise AssertionError("not found in run_all_tests.sh: %s ... %s" % (start, end))
    return m.group(0)


def extract_run_all_run_fn():
    src = RUN_ALL.read_text(encoding="utf8")
    m = re.search(r"^run \(\) \{.*?^\}", src, re.S | re.M)
    if not m:
        raise AssertionError("run() function not found in run_all_tests.sh")
    return m.group(0)


class TestHonestSweep(unittest.TestCase):
    # ---- (a) multiple failure reasons must all be named ----
    def test_a1_timeout_with_failed_check_names_both(self):
        code, text, data = run_sweep({"slow_fail.py": child("1/2 passed", 124)})
        self.assertEqual(code, 1)
        self.assertEqual(data["suites"][0]["state"], "TIMEOUT")
        self.assertIn("timeout", text.lower())
        self.assertIn("1 check(s) failed", text)

    def test_a2_no_result_with_nonzero_rc_names_both(self):
        code, text, data = run_sweep({"crash.py": child("stopped", 3)})
        self.assertEqual(code, 1)
        self.assertEqual(data["suites"][0]["state"], "NO RESULT")
        self.assertIn("no tally line", text)
        self.assertIn("exit rc=3", text)

    def test_a3_fail_with_nonzero_rc_names_both(self):
        code, text, data = run_sweep({"bad.py": child("1/2 passed", 3)})
        self.assertEqual(code, 1)
        self.assertEqual(data["suites"][0]["state"], "FAIL")
        self.assertIn("1 check(s) failed", text)
        self.assertIn("exit rc=3", text)

    def test_a4_verdict_names_both_suite_and_folder_integrity_failures(self):
        code, text, _ = run_sweep(
            {"bad.py": child("1/2 passed", 1)},
            inplace=[("constitution.py", "FAIL rc=1")],
        )
        self.assertEqual(code, 1)
        verdict = text.split("  VERDICT", 1)[1]
        result_line = next(l for l in verdict.splitlines() if "RESULT: FAIL" in l)
        self.assertIn("suites not clean", result_line)
        self.assertIn("folder integrity", result_line)
        self.assertIn("constitution.py", result_line)
        self.assertIn("bad.py", result_line)

    def test_a5_verdict_names_unmeasured_alongside_fail(self):
        code, text, _ = run_sweep(
            {"bad.py": child("1/2 passed", 1)},
            extra_absent=True,
        )
        self.assertEqual(code, 1)
        verdict = text.split("  VERDICT", 1)[1]
        self.assertIn("also not measured:", verdict)
        self.assertIn("missing_suite.py", verdict)

    def test_a6_verdict_names_both_suite_fail_and_blocked_gates(self):
        code, text, _ = run_sweep(
            {"bad.py": child("1/2 passed", 1)},
            gates=1,
            ci=False,
        )
        self.assertEqual(code, 1)
        verdict = text.split("  VERDICT", 1)[1]
        result_line = next(l for l in verdict.splitlines() if "RESULT: FAIL" in l)
        self.assertIn("suites not clean", result_line)
        self.assertIn("gates BLOCKED", result_line)

    # ---- (c) checks must not pass a failure ----
    def test_c1_results_failed_without_passed_fails(self):
        code, _, data = run_sweep({"only_fail.py": child("RESULTS: 3 failed", 0)})
        self.assertEqual(code, 1)
        self.assertEqual(data["suites"][0]["state"], "FAIL")
        self.assertEqual(data["suites"][0]["failed"], 3)

    def test_c2_slash_all_pass_with_explicit_failed_fails(self):
        code, _, data = run_sweep({"mixed.py": child("10/10 passed, 2 failed", 0)})
        self.assertEqual(code, 1)
        self.assertEqual(data["suites"][0]["state"], "FAIL")
        self.assertEqual(data["suites"][0]["failed"], 2)

    def test_c3_slash_failure_not_masked_by_explicit_zero_failed(self):
        code, _, data = run_sweep({"masked.py": child("8/10 passed, 0 failed", 0)})
        self.assertEqual(code, 1)
        self.assertEqual(data["suites"][0]["state"], "FAIL")
        self.assertEqual(data["suites"][0]["failed"], 2)
    def test_c4_run_all_tests_counts_a_failed_bundle_check(self):
        block = lines_from('"$PY" verify_bundle.py', "fi")
        for rc, want in ((3, 1), (0, 0)):
            out = shell_run({"verify_bundle.py": child("bundle", rc)}, block)
            self.assertIn("FAILED=%d " % want, out)
            self.assertEqual("(exit 3)" in out, rc == 3, out)

    def test_c5_run_all_tests_counts_an_exit_after_a_passing_tally(self):
        run_fn = extract_run_all_run_fn()
        for line, rc, want in (("5/5 passed", 2, "TOTAL=5 FAILED=1"), ("5/5 passed", 0, "TOTAL=5 FAILED=0"),
                               ("3/5 passed", 1, "TOTAL=3 FAILED=2"), ("0/0 passed", 0, "TOTAL=0 FAILED=0"),
                               ("8/10 passed, 0 failed", 0, "TOTAL=8 FAILED=2"),
                               ("10/10 passed, 2 failed", 0, "TOTAL=10 FAILED=2")):
            out = shell_run({"suite.py": child(line, rc)}, run_fn + "\nrun suite.py 10")
            self.assertIn(want + " ", out, (line, rc))

    def test_c6_run_all_tests_counts_a_failed_yield_run(self):
        block = lines_from('if "$PY" sim_yield_safety.py', "fi")
        for rc, want in ((1, 1), (0, 0)):
            self.assertIn("FAILED=%d " % want, shell_run({"sim_yield_safety.py": child("curves", rc)}, block))

    def test_d1_one_cause_adds_no_second_reading(self):
        code, text, _ = run_sweep({"bad.py": child("1/2 passed", 0)})
        self.assertEqual(code, 1)
        self.assertNotIn("[reasons:", text)
        self.assertNotIn("also not measured", text)


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(TestHonestSweep)
    )
    ran = result.testsRun - len(result.skipped)
    passed = ran - len(result.errors) - len(result.failures)
    print("B_HONEST_SWEEP: %d/%d passed" % (passed, ran))
    sys.exit(0 if result.wasSuccessful() and ran else 1)
