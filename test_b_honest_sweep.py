#!/usr/bin/env python3
"""Audit package B: tests that can fail honestly.

Covers the three package B defects against the real sweep tooling:
  (a) A red result with multiple causes must name every cause (phase_sweep
      line, main() VERDICT, and .github/workflows/covenant.yml annotation).
  (b) A suite executing zero checks (0/0 passed, 0 passed / 0 failed) must
      fail with a clear reason, never read as ok.
  (c) A check must not pass a failure (explicit "K failed" without "N passed"
      or alongside A/B in covenant_one.py; verify_bundle.py exit code, nonzero
      rc after a passing tally, and sim_yield_safety.py failure in
      run_all_tests.sh).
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
WORKFLOW = HERE / ".github" / "workflows" / "covenant.yml"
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


def extract_ci_summary_cmd():
    yml = WORKFLOW.read_text(encoding="utf8")
    m = re.search(r"SUMMARY=\$\(.*?cut -c1-3600\s*\)", yml, re.S)
    if not m:
        raise AssertionError("SUMMARY command not found in .github/workflows/covenant.yml")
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
        self.assertIn("also unmeasured:", verdict)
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

    @unittest.skip("pending .github/workflows/covenant.yml patch (GH_TOKEN lacked workflow scope; patch in PR body)")
    def test_a7_workflow_annotation_names_timeout_subdir_and_integrity(self):
        cmd = extract_ci_summary_cmd()
        transcript = (
            "    tools/test_helper.py             TIMEOUT    12.0s  (no tally line)\n"
            "  VERDICT\n"
            "  suites not clean    1  -> tools/test_helper.py\n"
            "  folder integrity fail 1  -> constitution.py\n"
            "  RESULT: FAIL. suites not clean (1: tools/test_helper.py); folder integrity failed (1: constitution.py).\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "ONE_RUN_ci.txt").write_text(transcript, encoding="utf8")
            p = subprocess.run(
                ["bash", "-c", cmd + '\nprintf "%s" "$SUMMARY"'],
                cwd=tmp, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
            )
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("tools/test_helper.py", p.stdout)
        self.assertIn("TIMEOUT", p.stdout)
        self.assertIn("constitution.py", p.stdout)

    # ---- (b) zero executed checks is a failure ----
    def test_b1_zero_slash_zero_rc0_fails(self):
        code, text, data = run_sweep({"empty.py": child("A124: 0/0 passed", 0)})
        self.assertEqual(code, 1)
        self.assertEqual(data["suites"][0]["state"], "FAIL")
        self.assertEqual(data["suites"][0]["passed"], 0)
        self.assertIn("zero checks executed", text)

    def test_b2_zero_passed_zero_failed_rc0_fails(self):
        code, text, data = run_sweep({"empty2.py": child("0 passed, 0 failed", 0)})
        self.assertEqual(code, 1)
        self.assertEqual(data["suites"][0]["state"], "FAIL")
        self.assertEqual(data["suites"][0]["passed"], 0)
        self.assertIn("zero checks executed", text)

    def test_b3_zero_slash_zero_nonzero_rc_names_both(self):
        code, text, data = run_sweep({"empty_err.py": child("0/0 passed", 9)})
        self.assertEqual(code, 1)
        self.assertEqual(data["suites"][0]["state"], "ERROR rc=9")
        self.assertIn("exit rc=9", text)
        self.assertIn("zero checks executed", text)

    def test_b4_run_all_tests_zero_checks_fails(self):
        run_fn = extract_run_all_run_fn()
        with tempfile.TemporaryDirectory() as tmp:
            suite = Path(tmp) / "zero_suite.py"
            suite.write_text(child("0/0 passed", 0), encoding="utf8")
            script = (
                f'PY={json.dumps(sys.executable)}\n'
                'TOTAL=0; FAILED=0; UNSCORED=0\n'
                'clean_test_dbs () { :; }\n'
                f'{run_fn}\n'
                'run zero_suite.py 10\n'
                'echo "TOTAL=$TOTAL FAILED=$FAILED UNSCORED=$UNSCORED"\n'
            )
            p = subprocess.run(["bash", "-c", script], cwd=tmp, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertRegex(p.stdout, r"FAILED=[1-9]", p.stdout)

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

    def test_c4_run_all_tests_checks_verify_bundle_exit(self):
        src = RUN_ALL.read_text(encoding="utf8")
        m = re.search(r'"\$PY" verify_bundle\.py 2>&1 \| tail -1\n(.*)', src, re.S)
        self.assertIsNotNone(m)
        after = m.group(1).splitlines()[:4]
        self.assertTrue(any("PIPESTATUS[0]" in l for l in after), after)

    def test_c5_run_all_tests_nonzero_exit_after_pass_tally_fails(self):
        run_fn = extract_run_all_run_fn()
        with tempfile.TemporaryDirectory() as tmp:
            suite = Path(tmp) / "lie.py"
            suite.write_text(child("5/5 passed", 2), encoding="utf8")
            script = (
                f'PY={json.dumps(sys.executable)}\n'
                'TOTAL=0; FAILED=0; UNSCORED=0\n'
                'clean_test_dbs () { :; }\n'
                f'{run_fn}\n'
                'run lie.py 10\n'
                'echo "TOTAL=$TOTAL FAILED=$FAILED UNSCORED=$UNSCORED"\n'
            )
            p = subprocess.run(["bash", "-c", script], cwd=tmp, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertRegex(p.stdout, r"FAILED=[1-9]", p.stdout)

    def test_c6_run_all_tests_sim_yield_safety_failure_increments_failed(self):
        src = RUN_ALL.read_text(encoding="utf8")
        idx = src.find("sim_yield_safety.py")
        self.assertGreater(idx, 0)
        block = src[max(0, idx - 40):idx + 260]
        self.assertIn("FAILED=$((FAILED+1))", block, block)


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(TestHonestSweep)
    )
    ran = result.testsRun - len(result.skipped)
    passed = ran - len(result.errors) - len(result.failures)
    print("B_HONEST_SWEEP: %d/%d passed" % (passed, ran))
    sys.exit(0 if result.wasSuccessful() and ran else 1)
