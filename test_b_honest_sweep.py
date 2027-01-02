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
                (root / name).parent.mkdir(parents=True, exist_ok=True)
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


# The first line and the suite name are both needed for A129's zero-work exception.
A129 = "test_a129_bystanders.py"
A129_NOTICE = "  NOT MEASURED. private/bystanders.txt is absent (it is\nA129: "

# Selected tally and minimum failures. Exercise both readers with the same child output.
INVALID_RATIOS = {
    "over.py": ("2/1 passed", 1),
    "explicit_zero.py": ("2/1 passed, 0 failed", 1),
    "explicit_four.py": ("2/1 passed, 4 failed", 4),
    "empty_total.py": ("1/0 passed", 1),
    A129: (A129_NOTICE + "1/0 passed, 0 failed", 1),
    "leading.py": ("08/08 passed", 1),
    "leading_total.py": ("1/08 passed", 1),
    "wide.py": ("1000000000000000000/1000000000000000000 passed", 1),
    "wide_total.py": ("1/1000000000000000000 passed", 1),
}


class MethodCount(unittest.TextTestResult):
    """B-SUBTEST-TALLY-2026-12-29. Count successes in methods, as EA2 does."""
    passed = 0

    def addSuccess(self, test):
        self.passed += 1
        super().addSuccess(test)


def run_accounted(case, stream):
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(case)
    result = unittest.TextTestRunner(stream=stream, verbosity=2, resultclass=MethodCount).run(suite)
    ran = result.testsRun - len(result.skipped)
    return result, result.passed, ran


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

    def test_e1_invalid_ratio_cannot_cancel_another_failure(self):
        pair = [("real.py", child("1/2 passed", 1)), ("over.py", child(INVALID_RATIOS["over.py"][0]))]
        for order in (pair, pair[::-1]):
            code, text, data = run_sweep(dict(order))
            self.assertEqual([row["suite"] for row in data["suites"]], [name for name, _ in order])
            rows = {row["suite"]: row for row in data["suites"]}
            real, bad = rows["real.py"], rows["over.py"]
            self.assertEqual((real["state"], real["returncode"], real["passed"], real["failed"]),
                             ("FAIL", 1, 1, 1))
            self.assertIs(real["invalid_count"], False)
            self.assertIs(bad["invalid_count"], True)
            self.assertEqual((bad["state"], bad["returncode"], bad["passed"]), ("FAIL", 0, 0))
            self.assertGreaterEqual(bad["failed"], 1)
            self.assertEqual(data["totals"]["checks_passed"], 1)
            self.assertEqual(data["totals"]["checks_failed"], 1 + bad["failed"])
            self.assertEqual(data["totals"]["suites_not_clean"], 2)
            self.assertEqual((code, data["exit_code"]), (1, 1))
            self.assertIn("RESULT: FAIL", text)

    def test_e2_invalid_ratio_receipts_and_restored_controls(self):
        code, _, data = run_sweep({name: child(line) for name, (line, _) in INVALID_RATIOS.items()})
        self.assertEqual((code, data["exit_code"]), (1, 1))
        self.assertEqual(data["measured_nothing"], [])
        self.assertEqual([row["suite"] for row in data["suites"]], list(INVALID_RATIOS))
        for row in data["suites"]:
            case = row["suite"]
            self.assertIs(row["invalid_count"], True, case)
            self.assertEqual((row["state"], row["returncode"], row["passed"]), ("FAIL", 0, 0), case)
            self.assertGreaterEqual(row["failed"], INVALID_RATIOS[case][1], case)
            self.assertIsNone(row["zero_reason"], case)
        self.assertEqual(data["totals"]["checks_passed"], 0)
        self.assertEqual(data["totals"]["checks_failed"], sum(r["failed"] for r in data["suites"]))
        self.assertEqual(data["totals"]["suites_not_clean"], len(INVALID_RATIOS))

        # A573 records both zeros. Only the named suite supplies an applicable reason for CI.
        notice = child(A129_NOTICE + "0/0 passed")
        code, _, data = run_sweep({"over.py": child("2/2 passed"), A129: notice, "other.py": notice})
        self.assertEqual((code, data["exit_code"]), (0, 0))
        self.assertEqual(data["measured_nothing"], [A129, "other.py"])
        self.assertEqual([r["zero_reason"] for r in data["suites"]], [None, "no_private_list", None])
        self.assertTrue(all(r["invalid_count"] is False for r in data["suites"]))
        self.assertEqual((data["totals"]["checks_passed"], data["totals"]["checks_failed"]), (2, 0))

    def test_e3_shell_invalid_ratios_and_ordered_totals(self):
        # One bash process. Each scenario starts with fresh counters and prints its own checkpoint.
        files = {name: child(line) for name, (line, _) in INVALID_RATIOS.items()}
        files.update({"real.py": child("1/2 passed", 1), "restored.py": child("2/2 passed"),
                      "exit.py": child("2/2 passed", 1)})
        cases = [(("real.py", "over.py"), 1, 2), (("over.py", "real.py"), 1, 2)]
        cases.extend(((name,), 0, minimum) for name, (_, minimum) in INVALID_RATIOS.items())
        cases.extend([(("exit.py",), 2, 1), (("restored.py",), 2, 0)])
        body = [extract_run_all_run_fn()]
        for names, _, _ in cases:
            body.append("TOTAL=0; FAILED=0; UNSCORED=0")
            body.extend("run %s 10" % name for name in names)
            body.append('echo "CHECKPOINT $TOTAL $FAILED $UNSCORED"')
        out = shell_run(files, "\n".join(body))
        readings = re.findall(r"^CHECKPOINT (-?\d+) (-?\d+) (-?\d+)$", out, re.M)
        self.assertEqual(len(readings), len(cases), out)
        for (names, passes, minimum), reading in zip(cases, readings):
            total, failed, unscored = map(int, reading)
            self.assertEqual((total, unscored), (passes, 0), names)
            if minimum:
                self.assertGreaterEqual(failed, minimum, names)
            else:
                self.assertEqual(failed, 0, names)

    def test_e4_valid_ratio_retains_the_child_exit(self):
        code, _, data = run_sweep({"exit.py": child("2/2 passed", 1)})
        row, = data["suites"]
        self.assertEqual((code, data["exit_code"]), (1, 1))
        self.assertEqual((row["state"], row["returncode"]), ("ERROR rc=1", 1))
        self.assertIs(row["invalid_count"], False)
        self.assertEqual((row["passed"], row["failed"]), (2, 0))

    def test_e5_selected_ratio_variants_and_malformed_failure_field(self):
        cases = {"checks.py": ("2/1 checks", 1), "space.py": ("2\t/\t1 passed", 1),
                 "suffix.py": ("1/5 passed, 00 failed", 4),
                 "empty.py": ("1/0 checks, 0 failed", 1)}
        files = {name: child(line) for name, (line, _) in cases.items()}
        code, _, data = run_sweep(files)
        self.assertEqual((code, data["exit_code"]), (1, 1))
        self.assertEqual([r["suite"] for r in data["suites"]], list(files))
        body = [extract_run_all_run_fn()]
        for name in files:
            body += ["TOTAL=0; FAILED=0; UNSCORED=0", "run %s 10" % name,
                     'echo "CHECKPOINT $TOTAL $FAILED $UNSCORED"']
        out = shell_run(files, "\n".join(body))
        readings = re.findall(r"^CHECKPOINT (-?\d+) (-?\d+) (-?\d+)$", out, re.M)
        self.assertEqual(len(readings), len(files), out)
        for row, values in zip(data["suites"], readings):
            name = row["suite"]
            with self.subTest(name=name, runner="python"):
                self.assertEqual((row["state"], row["invalid_count"], row["passed"]), ("FAIL", True, 0))
                self.assertGreaterEqual(row["failed"], cases[name][1])
            with self.subTest(name=name, runner="shell"):
                passed, failed, unscored = map(int, values)
                self.assertEqual((passed, unscored), (0, 0))
                self.assertGreaterEqual(failed, cases[name][1])

    def test_e6_shell_sums_leave_room_for_an_absent_suite(self):
        # Start just below the signed limit. The second child would exhaust it.
        body = extract_run_all_run_fn() + """
TOTAL=8999999999999999999
run last.py 10
run too_far.py 10
run absent.py 10
"""
        out = shell_run({"last.py": child("1/1 passed"),
                         "too_far.py": child("223372036854775807/223372036854775807 passed")}, body)
        self.assertIn("TOTAL=9000000000000000000 FAILED=1 UNSCORED=1", out)
        self.assertIn("aggregate overflow", out)

    def test_e7_a_method_with_two_bad_subcases_counts_only_once(self):
        class Fixture(unittest.TestCase):
            def test_success(self):
                pass

            def test_mixed(self):
                with self.subTest(part="assertion"):
                    self.fail("example")
                with self.subTest(part="error"):
                    raise ValueError("example")

            @unittest.skip("no measurement")
            def test_skipped(self):
                pass

        result, passed, ran = run_accounted(Fixture, io.StringIO())
        self.assertEqual((passed, ran), (1, 2))
        self.assertEqual((len(result.failures), len(result.errors), len(result.skipped)), (1, 1, 1))
        self.assertFalse(result.wasSuccessful())

    def _read_both(self, cases, prefix):
        files = {"%s%d.py" % (prefix, i): child(c[0]) for i, c in enumerate(cases)}
        code, _, data = run_sweep(files)
        self.assertEqual((code, data["exit_code"]), (1, 1))
        self.assertEqual([r["suite"] for r in data["suites"]], list(files))
        body = [extract_run_all_run_fn()]
        for name in files:
            body += ["TOTAL=0; FAILED=0; UNSCORED=0", "run %s 10" % name,
                     'echo "CHECKPOINT $TOTAL $FAILED $UNSCORED"']
        out = shell_run(files, "\n".join(body))
        readings = re.findall(r"^CHECKPOINT (-?\d+) (-?\d+) (-?\d+)$", out, re.M)
        self.assertEqual(len(readings), len(cases), out)
        return data, out, readings

    def test_e8_only_whole_unambiguous_fields_receive_credit(self):
        # TALLY-FIELDS-2026-12-30. Real children through both readers. An
        # unrelated ratio must neither hide a failure nor invent one.
        # Each row gives child output, credited passes, failures, invalid.
        cases = [
            ("2/2 checksums verified, 1/2 passed", 1, 1, False),
            ("1/2 checksums verified, 2/2 passed", 2, 0, False),
            ("2/2 checksums verified, 3/2 passed", 0, 1, True),
            ("RESULTS: 2/2 checksums, 1/2 checks passed", 1, 1, False),
            ("1/2 passed\n2/2 checksums verified", 1, 1, False),
            ("1/2 passedness, 2/2 PASSED, 3 failedness", 2, 0, False),
            ("2/2 checks, 1/2 passed", 0, 1, True),
            ("1/5 passed, 2/2 checks", 0, 4, True),
            ("2/2 passed, 3/2 passed", 0, 1, True),
            ("3/2 passed, 2/2 passed", 0, 1, True),
            ("2 passed, 2/2 checks", 0, 1, True),
            ("2/2 checks, 0 failed, 7 FAILED", 0, 7, True),
            ("1/5 checks, FINDINGS: 0", 0, 4, True),
            ("FINDINGS: 0, 2/2 passed, 7 failed", 0, 7, True),
            ("2/2 passed, 7\tFAILED", 2, 7, False),
            ("-3/3 passed", 0, 1, True),
            ("1.3/3 passed", 0, 1, True),
            ("RESULTS: 1/1 suites passed", 1, 0, False),
            ("2\t/\t2 CHECKS passed, 0 failed", 2, 0, False),
            ("2 passed, 0 failed", 2, 0, False),
            ("1/1 checksums verified", None, None, False),
            ("1/1 passedness", None, None, False),
            ("RESULTS: 1/2", 1, 1, False),
            ("RESULTS: 1/2 tests passed", 1, 1, False),
            ("RESULTS: 2/2", 2, 0, False),
            ("RESULTS: 2/1, 4 failed", 0, 4, True),
            ("RESULTS: 1/2, 2/2 passed", 0, 1, True),
            ("RESULTS: 1/2 checksums verified", None, None, False),
            ("2/2 passed, 1.0 failed", 0, 1, True),
            ("7 FAILED, 2/2 passed", 2, 7, False),
        ]
        data, out, readings = self._read_both(cases, "field")
        for (line, p, f, invalid), row, counts in zip(cases, data["suites"], readings):
            with self.subTest(line=line, reader="python"):
                state = "NO RESULT" if p is None else "FAIL" if f else "ok"
                self.assertEqual((row["state"], row["passed"], row["failed"], row["invalid_count"]),
                                 (state, p, f, invalid))
            with self.subTest(line=line, reader="shell"):
                self.assertEqual(tuple(map(int, counts)), (p or 0, f or 0, int(p is None)))
        self.assertEqual(out.count("[invalid tally, no pass credit]"), sum(c[3] for c in cases))

    def test_e9_later_success_never_masks_a_failed_summary(self):
        # TALLY-HISTORY-2026-12-30. Expected passes, failures and whether
        # the counts conflict. Keep the normal last successful subtotal.
        cases = [
            ("2/2 passed, 2/2 passed", 0, 1, True),
            ("2/2 passed, 2/2 checks", 0, 1, True),
            ("2/2 passed, 0 failed, 0 failed", 0, 1, True),
            ("2/2 passed, 1/2 passed", 0, 1, True),
            ("1/2 passed, 2/2 passed", 0, 1, True),
            ("1/2 passed\n2/2 passed", 0, 1, True),
            ("3 failed\n1/1 passed", 0, 3, True),
            ("1/5 checks\nnoise\n2/2 passed, 0 failed", 0, 4, True),
            ("2/1 passed\n2/2 checks", 0, 1, True),
            ("2/1 passed\nRESULTS: 1/2 checksums", 0, 1, True),
            ("2/2 checksums, 1/2 passed\nALL PASS", 0, 1, True),
            ("2/2 passed\n1/2 passed", 1, 1, False),
            ("1/1 passed\n2/2 passed", 2, 0, False),
            ("2/2 checksums, 1/2 passed", 1, 1, False),
            ("1/2 checksums, 2/2 passed", 2, 0, False),
            ("2/2 passed\n0 failed", 2, 0, False),
        ]
        data, out, readings = self._read_both(cases, "history")
        for (line, p, f, invalid), row, values in zip(cases, data["suites"], readings):
            with self.subTest(line=line, reader="python"):
                self.assertEqual((row["state"], row["passed"], row["failed"], row["invalid_count"]),
                                 ("FAIL" if f else "ok", p, f, invalid))
            with self.subTest(line=line, reader="shell"):
                self.assertEqual(tuple(map(int, values)), (p, f, 0))
        self.assertEqual(out.count("[invalid tally, no pass credit]"), sum(c[3] for c in cases))

    def test_e10_do_not_credit_the_tail_of_a_malformed_number(self):
        # TALLY-OPERAND-2026-12-30. The 2 in "?/2 passed" is not a
        # standalone pass count. Preserve conventional suite prefixes.
        bad = [
            "?/2 passed", "1//2 passed", "1e2/2 passed", "1_2/2 passed",
            "12,002/2 passed", "1.5/2 passed", "1/2/2 passed",
            "MISSING / 2 passed", "MISSING /\t2 passed", "9 / / 2 passed",
            "0x2/2 passed", "1/a2 passed", "2/2 passed, 1e0 failed",
            "RESULTS: ?/2 passed", "A42: 1//2 passed", "1/2/2 checks",
        ]
        controls = [
            ("2 passed", 2, 0), ("A42: 2/2 passed", 2, 0),
            ("A42:2/2 passed", 2, 0), ("B: 1/2 passed", 1, 1),
            ("RESULTS: 2/2", 2, 0), ("2 passed,0 failed", 2, 0),
            ("1/2 checksums verified, 2 passed", 2, 0),
            ("2/2 checksums verified, 1/2 passed", 1, 1),
        ]
        cases = [(line, 0, 1) for line in bad] + controls
        data, out, readings = self._read_both(cases, "operand")
        for (line, p, f), row, values in zip(cases, data["suites"], readings):
            with self.subTest(line=line, reader="python"):
                self.assertEqual((row["state"], row["passed"], row["failed"], row["invalid_count"]),
                                 ("FAIL" if f else "ok", p, f, line in bad))
            with self.subTest(line=line, reader="shell"):
                self.assertEqual(tuple(map(int, values)), (p, f, 0))
        self.assertEqual(out.count("[invalid tally, no pass credit]"), len(bad))

    def test_e11_prefixed_failure_history_and_zero_controls(self):
        # TALLY-PREFIX-2026-12-30. Positive evidence can precede the last
        # pass, follow a zero on the same line, or carry a suite label.
        # The TCO1 control is an actual successful check's description.
        tco = ("ok   TCO1.1 his reflex fires and asks are counted in the last hour only "
               "(2 fires; 2 answered, 1 failed)")
        cases = [
            ("A42: 3 failed\n2/2 passed", 0, 3, True),
            ("0 failed, 3 failed\n2/2 passed", 0, 3, True),
            ("FINDINGS: 0, 3 failed\n2/2 passed", 0, 3, True),
            ("2/2 passed\n0 failed", 2, 0, False),
            ("3 failed\n2/2 passed", 0, 3, True),
            ("A42: 3/4 passed\n2/2 passed", 0, 1, True),
            ("A42:3 FAILED:", None, 3, False),
            ("A42: 0 failed, 3 failed", 0, 3, True),
            ("A42: 3 failed, 0 failed", 0, 3, True),
            ("B:\t3\tFAILED\n1/1 checks", 0, 3, True),
            ("B_HONEST_SWEEP: 3 failed\n4 failed\n3/3 passed", 0, 4, True),
            ("A42: 3 failed\n0 failed\n1/2 passed", 0, 3, True),
            ("2/2 passed\nA42: 3 failed", None, 3, False),
            ("2/2 passed\nA42: 0 failed", 2, 0, False),
            ("2/2 passed\nA42: 0 failed, 1 skipped", 2, 0, False),
            ("A42: 3 failedness\n2/2 passed", 2, 0, False),
            ("A42: 3 failed attempts were retried\n2/2 passed", 2, 0, False),
            (tco + "\nTCO1: 15/15 passed", 15, 0, False),
            ("2/2 passed\n" + tco, 2, 0, False),
            ("3 FAILED:\n2/2 passed", 0, 3, True),
            ("2/2 passed\nA42: 0 failed, 0 failed", 0, 1, True),
            ("A42: 3 failed\n2/2 checksums verified", None, 3, False),
        ]
        data, out, readings = self._read_both(cases, "prefix")
        for (line, p, f, invalid), row, values in zip(cases, data["suites"], readings):
            with self.subTest(line=line, reader="python"):
                self.assertEqual((row["state"], row["passed"], row["failed"], row["invalid_count"]),
                                 ("FAIL" if f else "ok", p, f, invalid))
            with self.subTest(line=line, reader="shell"):
                self.assertEqual(tuple(map(int, values)), (p or 0, f, 0))
        self.assertEqual(out.count("[invalid tally, no pass credit]"), sum(c[3] for c in cases))

    def test_e12_prefix_extension_does_not_widen_uncounted_success(self):
        # TALLY-PREFIX-MARKER-2026-12-30. An explicit RESULTS line is
        # evidence about the final verdict even if it cannot be scored.
        name = "test_vc1_verdict_cache.py"
        verdict = "VC1: ALL INVARIANTS HELD"
        for suffix, marker, failures in [
                ("", True, None), ("0 failed", True, None), ("A42: 0 failed", True, None),
                ("RESULTS: 0 failed", False, 0), ("RESULTS: 1/2 checksums", False, None),
                ("RESULTS: pending", False, None), ("A42: 1 failed", False, 1),
                ("FINDINGS: 0, 3 failed", False, 3)]:
            with self.subTest(suffix=suffix):
                code, _, report = run_sweep({name: child(verdict + "\n" + suffix)})
                row, = report["suites"]
                self.assertIs(row["uncounted_pass"], marker)
                self.assertEqual(row["failed"], failures)
                self.assertEqual(code, int(bool(failures)))

    def test_e13_crlf_does_not_hide_a_prefixed_failure(self):
        # TALLY-CRLF-2026-12-30. Some Windows greps silently translate CRLF.
        # Require a byte-preserving pipe in the fixture, including on Windows.
        # Write bytes in the child so the host never expands LF a second time.
        cases = [
            (b"A42: 3 failed\r\n2/2 passed\r\n", 0, 3, 0),
            (b"2/2 passed\r\nA42: 3 failed\r\n", 0, 3, 0),
            (b"A42: 3 failed\n2/2 passed\n", 0, 3, 0),
            (b"A42: 3 failed\r\n2/2 passed\n", 0, 3, 0),
            (b"A42: 0 failed\r\n2/2 passed\r\n", 2, 0, 0),
            (b"A42: 3 failed attempts were retried\r\n2/2 passed\r\n", 2, 0, 0),
            (b"A42: 3 fa\riled\r\n2/2 passed\r\n", 2, 0, 0),
            (b"2/2 pa\rssed\r\n", 0, 0, 1),
            (b"RESULTS: 1/2\r\n", 1, 1, 0),
        ]
        files = {"end%d.py" % i: "import sys\nsys.stdout.buffer.write(%r)\n" % raw
                 for i, (raw, *_) in enumerate(cases)}
        body = [extract_run_all_run_fn(), r"""
# Keep a suffix after the terminator. Git Bash strips a final CRLF
# from command substitution even when grep emitted both bytes.
if [[ $(printf 'probe\r\n' | command grep -U probe; printf x) == $'probe\r\nx' ]]; then
  grep () { command grep -U "$@"; }
elif [[ $(printf 'probe\r\n' | command grep probe; printf x) != $'probe\r\nx' ]]; then
  echo "Cannot test line endings with a byte-preserving grep" >&2
  exit 1
fi
"""]
        for name in files:
            body += ["TOTAL=0; FAILED=0; UNSCORED=0", "run %s 10" % name,
                     'echo "CHECKPOINT $TOTAL $FAILED $UNSCORED"']
        out = shell_run(files, "\n".join(body))
        readings = re.findall(r"^CHECKPOINT (-?\d+) (-?\d+) (-?\d+)$", out, re.M)
        self.assertEqual(len(readings), len(cases), out)
        for (raw, p, f, unscored), row in zip(cases, readings):
            with self.subTest(raw=raw):
                self.assertEqual(tuple(map(int, row)), (p, f, unscored))

    def test_e14_native_grep_cannot_join_split_words(self):
        # The default Windows grep can erase a CR even inside a word.
        # Exercise both the selector and the field reader without a wrapper.
        cases = [
            (b"A42: 3 fa\riled\r\n2/2 passed\r\n", 2, 0, 0),
            (b"3 fa\riled, 2/2 passed\r\n", 2, 0, 0),
            (b"2/2 pa\rssed\r\n", 0, 0, 1),
            (b"RESULTS: 2/2 pa\rssed\r\n", 0, 0, 1),
            (b"A42: 3 failed\r\n2/2 passed\r\n", 0, 3, 0),
            (b"2/2 passed\r\n", 2, 0, 0),
        ]
        files = {"raw%d.py" % i: "import sys\nsys.stdout.buffer.write(%r)\n" % raw
                 for i, (raw, *_) in enumerate(cases)}
        body = [extract_run_all_run_fn()]
        for name in files:
            body += ["TOTAL=0; FAILED=0; UNSCORED=0", "run %s 10" % name,
                     'echo "CHECKPOINT $TOTAL $FAILED $UNSCORED"']
        out = shell_run(files, "\n".join(body))
        readings = re.findall(r"^CHECKPOINT (-?\d+) (-?\d+) (-?\d+)$", out, re.M)
        self.assertEqual(len(readings), len(cases), out)
        for (raw, p, f, unscored), row in zip(cases, readings):
            with self.subTest(raw=raw):
                self.assertEqual(tuple(map(int, row)), (p, f, unscored))

    # TALLY-PROSE-2026-12-30. Success detail from SC5.3, including its
    # formatter. The amendment is the subject of a verb, not a count.
    SC_DETAIL = ("  ok   SC5.3 staged: the real check() gives a suite exactly the environment "
                 "the real phase_sweep gives it, and that is not the caller's "
                 "(the code before A338 passed the caller's through)")

    def test_e15_success_description_is_not_a_tally(self):
        detail = self.SC_DETAIL
        end = "SC2: 35/35 passed"
        # Check both directions and both readers. No blanket exemption for
        # ok lines, malformed operands, or another field on the same line.
        cases = [
            (detail + "\n" + end, 35, 0, False),
            (end + "\n" + detail, 35, 0, False),
            (detail, None, None, False),
            (detail + "\r\nSC2: 34/35 passed", 34, 1, False),
            ("ok   B7.1 before A42 passed the input\n2 passed", 2, 0, False),
            ("SC2: 2 failed\r\n" + detail + "\r\n" + end, 0, 2, True),
            ("A338: 2 failed\n" + end, 0, 2, True),
            (detail + ", 3 failed\n" + end, 0, 3, True),
            (detail + ", 1/2 passed", 1, 1, False),
            (detail + ", 2/2 passed, 2/2 passed", 0, 1, True),
            (detail + ", MISSING / 2 passed\n" + end, 0, 1, True),
            ("ok   B7.1 bad 1/a2 passed the input\n" + end, 0, 1, True),
            ("ok   B7.1 bad 1e2/2 passed\n" + end, 0, 1, True),
            ("ok   B7.1 bad 1 / A338 passed the input\n" + end, 0, 1, True),
            ("ok   B7.1 bad A338/2 passed\n" + end, 0, 1, True),
            ("A338 passed\n" + end, 0, 1, True),
        ]
        data, out, readings = self._read_both(cases, "prose")
        for (raw, p, f, invalid), row, counts in zip(cases, data["suites"], readings):
            with self.subTest(raw=raw, reader="python"):
                state = "NO RESULT" if p is None else "FAIL" if f else "ok"
                self.assertEqual((row["state"], row["passed"], row["failed"], row["invalid_count"]),
                                 (state, p, f, invalid))
            with self.subTest(raw=raw, reader="shell"):
                self.assertEqual(tuple(map(int, counts)), (p or 0, f or 0, int(p is None)))
        self.assertEqual(out.count("[invalid tally, no pass credit]"), sum(c[3] for c in cases))

    def test_e16_success_description_cannot_supply_or_replace_a_marker(self):
        name = "test_vc1_verdict_cache.py"
        for prefix, suffix, expected in [
                ("VC1: ALL INVARIANTS HELD\n", "", True),
                ("VC1: ALL INVARIANTS HELD\n", "\nRESULTS: pending", False),
                ("", "", False)]:
            with self.subTest(prefix=prefix, suffix=suffix):
                code, _, report = run_sweep({name: child(prefix + self.SC_DETAIL + suffix)})
                row, = report["suites"]
                self.assertIs(row["uncounted_pass"], expected)
                self.assertEqual(row["state"], "ok" if prefix else "NO RESULT")
                self.assertEqual(code, int(not prefix))

    def test_e17_arithmetic_assertion_labels_are_not_totals(self):
        # TALLY-PROSE-2026-12-30. Two successful K2 assertions compare the
        # counts of a historical sweep. Neither supplies today's result.
        first = "  PASS: C1 passed == 1147 -- 1147"
        second = "  PASS: C2 failed == 7 -- 7"
        end = "25/25 passed"
        cases = [
            (first + "\r\n" + second + "\r\n" + end, 25, 0, False),
            (first + "\n" + second, None, None, False),
            (first + ", 1/2 passed", 1, 1, False),
            (second + ", 3 failed\n" + end, 0, 3, True),
            (first + ", 3/2 passed\n" + end, 0, 1, True),
            (first + "0\n" + end, 0, 1, True),
            (first + "/1147 passed\n" + end, 0, 1, True),
            (first.replace("PASS:", "FAIL:") + "\n" + end, 0, 1, True),
            (second.replace("-- 7", "-- 6") + "\n" + end, 0, 1, True),
            (second.replace("PASS:", "FAIL:") + "\n" + end, 0, 1, True),
            ("2 failed\n" + first + "\n" + end, 0, 2, True),
        ]
        data, out, readings = self._read_both(cases, "assertion")
        for (raw, p, f, invalid), row, counts in zip(cases, data["suites"], readings):
            with self.subTest(raw=raw, reader="python"):
                self.assertEqual((row["passed"], row["failed"], row["invalid_count"]),
                                 (p, f, invalid))
            with self.subTest(raw=raw, reader="shell"):
                self.assertEqual(tuple(map(int, counts)), (p or 0, f or 0, int(p is None)))
        self.assertEqual(out.count("[invalid tally, no pass credit]"), sum(c[3] for c in cases))

    def test_e18_windows_text_translation_keeps_the_failure(self):
        # TALLY-TEXT-CRLF-2026-12-30. Printing an existing CRLF through
        # Windows text output adds a second CR. Write those exact bytes
        # here on every host. Keep CR inside a word significant.
        cases = [
            (b"SC2: 2 failed\r\r\n35/35 passed\r\n", 0, 2, 0),
            (b"2/2 passed\r\r\nA42: 3 failed\r\r\n", 0, 3, 0),
            (b"  PASS: C1 passed == 1147 -- 1147\r\r\n"
             b"  PASS: C2 failed == 7 -- 7\r\r\n25/25 passed\r\n", 25, 0, 0),
            (b"  PASS: C2 failed == 7 -- 6\r\r\n25/25 passed\r\n", 0, 1, 0),
            (b"A42: 0 failed\r\r\n2/2 passed\r\r\n", 2, 0, 0),
            (b"3 fa\riled\r\r\n2/2 passed\r\n", 2, 0, 0),
            (b"2/2 pa\rssed\r\r\n", 0, 0, 1),
            (b"2/2 pa\r\rssed\r\r\n", 0, 0, 1),
        ]
        files = {"textend%d.py" % i: "import sys\nsys.stdout.buffer.write(%r)\n" % raw
                 for i, (raw, *_) in enumerate(cases)}
        body = [extract_run_all_run_fn()]
        for name in files:
            body += ["TOTAL=0; FAILED=0; UNSCORED=0", "run %s 10" % name,
                     'echo "CHECKPOINT $TOTAL $FAILED $UNSCORED"']
        out = shell_run(files, "\n".join(body))
        readings = re.findall(r"^CHECKPOINT (-?\d+) (-?\d+) (-?\d+)$", out, re.M)
        self.assertEqual(len(readings), len(cases), out)
        for (raw, p, f, unscored), row in zip(cases, readings):
            with self.subTest(raw=raw):
                self.assertEqual(tuple(map(int, row)), (p, f, unscored))

    # NATIVE SUMMARIES, 2027-01-01. Two study programs end "N checks, K failed" or "N cases, K failed". Real children
    # print what the studies print, and the real main() gives the verdict. The studies themselves are not in this tree.
    CASESET = "ops/caseset_2026-12-17/test_caseset_guards.py"
    SCORER = "ops/recognition_test/test_score_both_ways.py"

    @staticmethod
    def native(study, failed=()):
        """What a run of that study prints, as rows, then its summary. `failed` are the rows that fail."""
        if study.endswith("test_caseset_guards.py"):
            rows = ["%s guard %d holds" % ("FAIL" if i in failed else "ok  ", i) for i in range(6)]
            return rows + ["6 checks, %d failed" % len(failed)]
        rows = []
        for i in range(9):
            want = "H1" if i in (1, 6) else "H0"
            got = want if i not in failed else {"H0": "H1", "H1": "H0"}[want]
            rows.append("%s  case %d -> %s%s  (got %s)" % ("FAIL" if i in failed else "ok  ", i, want,
                                                           " (p = 1/8, not < 0.01)" if i == 8 else "", got))
        return rows + ["9 cases, %d failed" % len(failed)]

    def native_run(self, study, rows, code=0):
        exit_code, text, data = run_sweep({study: child("\n".join(rows), code)})
        row, = data["suites"]
        return exit_code, text, row

    def test_n1_a_clean_study_is_counted_by_its_rows(self):
        for study, n in ((self.CASESET, 6), (self.SCORER, 9)):
            with self.subTest(study=study):
                code, text, row = self.native_run(study, self.native(study))
                self.assertEqual((code, row["state"], row["passed"], row["failed"], row["returncode"],
                                  row["invalid_count"]), (0, "ok", n, 0, 0, False), text[-1500:])
                self.assertIn("%d/%d passed, 0 failed [" % (n, n), text)

    def test_n2_a_failed_control_is_a_failure_whatever_the_exit_code(self):
        for study, n in ((self.CASESET, 6), (self.SCORER, 9)):
            for exit_code in (0, 1):
                with self.subTest(study=study, exit_code=exit_code):
                    code, text, row = self.native_run(study, self.native(study, failed=(0,)), exit_code)
                    self.assertEqual((code, row["state"], row["passed"], row["failed"], row["invalid_count"]),
                                     (1, "FAIL", n - 1, 1, False), text[-1500:])

    def test_n3_a_nonzero_exit_after_a_clean_summary_is_not_a_pass(self):
        for study in (self.CASESET, self.SCORER):
            with self.subTest(study=study):
                code, _, row = self.native_run(study, self.native(study), 3)
                self.assertEqual((code, row["state"], row["returncode"]), (1, "ERROR rc=3", 3))

    def test_n4_a_summary_its_rows_do_not_bear_out_is_refused(self):
        for study, unit, n in ((self.CASESET, "checks", 6), (self.SCORER, "cases", 9)):
            good = self.native(study)
            one_bad = self.native(study, failed=(2,))
            broken = {
                "a row missing": good[:2] + good[3:],
                "a row missing and the summary lowered": good[:2] + good[3:-1] + ["%d %s, 0 failed" % (n - 1, unit)],
                "a row given twice": good[:2] + good[1:2] + good[3:],
                "a row too many": good[:-1] + [good[0].replace("0", "z", 1)] + good[-1:],
                "a failed row, summary says 0": one_bad[:-1] + good[-1:],
                "no failed row, summary says 1": good[:-1] + ["%d %s, 1 failed" % (n, unit)],
                "no rows": good[-1:],
                "zero work": ["0 %s, 0 failed" % unit],
                "a line that is not a row": good[:1] + ["Traceback (most recent call last):"] + good[1:],
                "a mark nobody uses": ["okay" + good[0][4:]] + good[1:],
            }
            for name, rows in broken.items():
                with self.subTest(study=study, name=name):
                    line, passed, failed, invalid = runner._read_native_summary(study, "\n".join(rows))
                    self.assertEqual((passed, invalid), (0, True), line)
                    self.assertGreaterEqual(failed, 1)
                    self.assertIn("[refused: ", line)
            # One of them through a real child and the real verdict. The rest are the same four values.
            code, text, row = self.native_run(study, broken["a row missing and the summary lowered"])
            self.assertEqual((code, row["state"], row["passed"], row["invalid_count"]), (1, "FAIL", 0, True), text[-1500:])

    def test_n5_no_summary_at_the_end_is_no_result(self):
        for study, unit, n in ((self.CASESET, "checks", 6), (self.SCORER, "cases", 9)):
            good = self.native(study)
            for name, rows in {"nothing printed": [""], "rows only": good[:-1],
                               "something after it": good + ["Exception ignored in: x"],
                               "the other study's word": good[:-1] + [good[-1].replace(unit, "tests")],
                               "a padded count": good[:-1] + ["0" + good[-1]]}.items():
                with self.subTest(study=study, name=name):
                    self.assertEqual(runner._read_native_summary(study, "\n".join(rows)), ("", None, None, False))
            code, _, row = self.native_run(study, good[:-1])
            self.assertEqual((code, row["state"], row["passed"]), (1, "NO RESULT", None))

    def test_n6_the_scorer_row_must_say_what_its_mark_says(self):
        good = self.native(self.SCORER)
        for name, row0 in {"ok on a wrong verdict": good[0].replace("(got H0)", "(got H1)"),
                           "no verdict given": good[0].replace("  (got H0)", "")}.items():
            with self.subTest(name=name):
                code, _, row = self.native_run(self.SCORER, [row0] + good[1:])
                self.assertEqual((code, row["state"], row["passed"], row["invalid_count"]), (1, "FAIL", 0, True))

    def test_n7_the_native_form_is_read_for_these_two_paths_only(self):
        self.assertEqual(set(runner.NATIVE_SUMMARIES), {self.CASESET, self.SCORER})
        for name in ("another.py", "test_caseset_guards.py"):
            with self.subTest(name=name):
                code, _, row = self.native_run(name, self.native(self.CASESET))
                self.assertEqual((code, row["state"], row["passed"]), (1, "NO RESULT", None))

if __name__ == "__main__":
    result, passed, ran = run_accounted(TestHonestSweep, sys.stderr)
    print("B_HONEST_SWEEP: %d/%d passed" % (passed, ran))
    sys.exit(0 if result.wasSuccessful() and ran else 1)
