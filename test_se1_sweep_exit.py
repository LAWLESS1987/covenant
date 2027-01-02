#!/usr/bin/env python3
"""SE1. Run real children through the sweep, verdict, transcript and pre-push reader."""
import contextlib
import io
import json
import os
from pathlib import Path
import signal
import sys
import tempfile
import unittest
from unittest.mock import patch

import covenant_one as runner

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
import prepush_linux  # noqa: E402


def child(line, code):
    return "print(%r, flush=True)\nraise SystemExit(%d)\n" % (line, code)


class SweepExit(unittest.TestCase):
    def report(self, scripts, expected, exit_code, *, repeat=1, info=False, budget=60, timeout=15, stop_at=None, stop_in=None):
        """Expected rows are (suite, state, passed, failed, returncode) in run order."""
        names = list(scripts)
        seen = []
        sweep = runner.phase_sweep

        def observe(say, only=None, repeat=1, verbose=False):
            try:
                return sweep(say, only=only, repeat=repeat, verbose=verbose)
            finally:
                seen.extend(runner.SWEPT)

        started = []

        def clean(work):
            started.append(work)
            if len(started) == stop_at:
                raise KeyboardInterrupt                       # ctrl-c, or a runner that is cancelled from outside

        real_env = runner.staged_env

        def reach(step, answer):
            if step == stop_in:
                raise KeyboardInterrupt
            return answer()

        # Isolate everything unrelated to the sweep. Never stage or query a real node.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, script in scripts.items():
                if script is not None:
                    (root / name).write_text(script, encoding="utf8")
            argv = ["covenant_one.py", "--ci", "--only", *names,
                    "--repeat", str(repeat), "--out", "trial.txt"]
            stdout = io.StringIO()
            with patch.multiple(runner, HERE=tmp, stage=lambda say: reach("stage", lambda: tmp),
                                staged_env=lambda: reach("env", real_env),
                                SUITES=[(n, timeout, "SE1") for n in names],
                                INFORMATIONAL={names[0]: "notes"} if info else {},
                                BUDGET_TOTAL_S=budget, phase_sweep=observe, clean_dbs=clean,
                                phase_identity=lambda say: None,
                                phase_coverage=lambda say: ([], [], 0, []),
                                phase_integrity=lambda say, transported: [],
                                phase_gates=lambda say: None, phase_live=lambda say: None,
                                phase_actions=lambda say, args, gates: []), \
                    patch.object(sys, "argv", argv), contextlib.redirect_stdout(stdout):
                code = runner.main()
            text = (root / "trial.txt").read_text(encoding="utf8")
            data = json.loads((root / "trial.results.json").read_bytes())

        self.assertEqual(text, stdout.getvalue())
        self.assertEqual(code, exit_code)
        self.assertEqual(data["exit_code"], exit_code)
        self.assertIn("  RESULT: %s." % ("PASS", "FAIL", "INCOMPLETE")[exit_code], text)
        self.assertEqual(data["schema"], "covenant-one-results-v1")
        self.assertEqual(len(seen), len(expected))
        self.assertEqual(len(data["suites"]), len(expected))
        position = 0
        bad = unmeasured = 0
        for row, raw, want in zip(seen, data["suites"], expected):
            name, state, passed, failed, rc = want
            self.assertIsInstance(row, tuple)
            s, st, seconds, p, f = row
            self.assertEqual((s, st, p, f), want[:4])
            self.assertEqual(raw["seconds"], round(seconds, 1))
            self.assertEqual(tuple(raw[k] for k in ("suite", "state", "passed", "failed", "returncode")), want)
            if rc is not None:
                self.assertIs(type(raw["returncode"]), int)
            label = "NOT RUN" if state == "NOTRUN" else state
            marker = "    %-34s %s " % (name, label)
            position = text.index(marker, position) + len(marker)
            if state in ("ABSENT", "NOTRUN"):
                unmeasured += 1
            elif state not in ("ok", "info"):
                bad += 1
        self.assertEqual(data["totals"], {
            "checks_passed": sum(r[2] or 0 for r in expected),
            "checks_failed": sum(r[3] or 0 for r in expected),
            "suites_not_clean": bad, "suites_unmeasured": unmeasured,
            "suites_not_finished": len(names) * repeat - len(expected)})
        legacy = dict(data, suites=[{k: v for k, v in r.items() if k != "returncode"}
                                    for r in data["suites"]])
        verdict = prepush_linux.verdict(text, data)
        self.assertEqual(verdict, prepush_linux.verdict(text, legacy))
        self.assertEqual(bool(verdict[0]), exit_code != 0)
        self.assertEqual(bool(prepush_linux.verdict(text, exit_code=code)[0]), exit_code != 0)
        if bad:
            for name, state, *_ in expected:
                if state not in ("ok", "info", "ABSENT", "NOTRUN"):
                    self.assertTrue(any(name in reason for reason in verdict[0]), verdict)
        return text

    def one(self, source, state, passed, failed, rc, code, **options):
        return self.report({"sample.py": source}, [("sample.py", state, passed, failed, rc)], code, **options)

    def test_pass_then_error(self):
        text = self.one(child("2/2 passed", 1), "ERROR rc=1", 2, 0, 1, 1)
        self.assertIn("2/2 passed", text)
        self.assertIn("        | 2/2 passed", text)

    def test_clean_and_skips(self):
        self.one(child("2/2 passed", 0), "ok", 2, 0, 0, 0)
        self.one(child("2 passed, 1 skipped", 0), "ok", 2, 0, 0, 0)
        self.one(child("0/0 passed", 0), "ok", 0, 0, 0, 0)

    def test_measured_nothing_is_named_apart_from_uncounted(self):
        """A573: 0/0 ran no check; ALL PASS ran some and gave no number. One line said of both that checks were real."""
        text = self.report({"none.py": child("0/0 passed", 0), "quiet.py": child("ALL PASS", 0), "two.py": child("2/2 passed", 0)},
                           [("none.py", "ok", 0, 0, 0), ("quiet.py", "ok", None, None, 0), ("two.py", "ok", 2, 0, 0)], 0)
        line = {k: next(x for x in text.splitlines() if x.startswith("  " + k)) for k in ("ran, measured 0", "passed, counted 0")}
        self.assertIn("1  -> none.py  (", line["ran, measured 0"])
        self.assertIn("1  -> quiet.py  (", line["passed, counted 0"])

    def test_the_pass_line_claims_only_what_was_measured(self):
        """A573, second half: PR 261's sweeps named suites that ran no check, then said everything was measured."""
        result = lambda text: next(x for x in text.splitlines() if x.startswith("  RESULT:"))
        text = self.report({"none.py": child("0/0 passed", 0), "two.py": child("2/2 passed", 0)},
                           [("none.py", "ok", 0, 0, 0), ("two.py", "ok", 2, 0, 0)], 0)
        self.assertNotIn("Everything", result(text))
        self.assertIn("1 suite ran no check here and proves nothing: none.py.", result(text))
        text = self.report({"two.py": child("2/2 passed", 0)}, [("two.py", "ok", 2, 0, 0)], 0)
        self.assertIn("Everything this runner names was measured and correct.", result(text))

    def test_empty_count_then_error(self):
        self.one(child("0/0 passed", 9), "ERROR rc=9", 0, 0, 9, 1)

    def test_zero_findings(self):
        self.one(child("FINDINGS: 0", 8), "ERROR rc=8", 1, 0, 8, 1)
        self.one(child("FINDINGS: 0", 0), "ok", 1, 0, 0, 0)

    def test_skip_then_error(self):
        self.one(child("1 passed, 1 skipped", 2), "ERROR rc=2", 1, 0, 2, 1)

    def test_mixed(self):
        self.report({"first.py": child("2 passed, 0 failed", 2), "next.py": child("3/3 passed", 0)},
                    [("first.py", "ERROR rc=2", 2, 0, 2), ("next.py", "ok", 3, 0, 0)], 1)

    def test_repeat(self):
        script = ("from pathlib import Path\nflag = Path('seen')\nagain = flag.exists()\n"
                  "flag.touch()\nprint('1/1 passed')\nraise SystemExit(7 if again else 0)\n")
        self.report({"same.py": script},
                    [("same.py", "ok", 1, 0, 0), ("same.py", "ERROR rc=7", 1, 0, 7)], 1, repeat=2)

    def test_cut_short_names_what_has_no_result(self):
        """A668: a cancelled run had 303 rows for 458 planned suites and said that 0 were unmeasured."""
        ok = child("1/1 passed", 0)
        line = lambda text: next(x for x in text.splitlines() if x.startswith("  suites not finished"))
        text = self.report({"a.py": ok, "b.py": ok, "c.py": ok}, [("a.py", "ok", 1, 0, 0)], 2, stop_at=2)
        self.assertEqual(line(text), "  suites not finished 2 of 3 planned  -> b.py, c.py")
        self.assertIn("  suites unmeasured   0", text)
        text = self.report({"a.py": ok, "b.py": ok}, [("a.py", "ok", 1, 0, 0)], 2, stop_at=2, repeat=2)
        self.assertEqual(line(text), "  suites not finished 3 of 4 planned  -> a.py, b.py, b.py")
        text = self.report({"a.py": child("0/1 passed", 1), "b.py": ok}, [("a.py", "FAIL", 0, 1, 1)], 1, stop_at=2)
        self.assertIn("  also not measured: b.py.", text)
        text = self.report({"a.py": None, "b.py": ok}, [("a.py", "ABSENT", None, None, None), ("b.py", "ok", 1, 0, 0)], 2)
        self.assertNotIn("suites not finished", text)
        for step in ("stage", "env"):                          # stopped while the folder is still being copied
            text = self.report({"a.py": ok, "b.py": ok}, [], 2, stop_in=step)
            self.assertEqual(line(text), "  suites not finished 2 of 2 planned  -> a.py, b.py")

    def test_failure_precedes_exit(self):
        self.one(child("1/2 passed", 3), "FAIL", 1, 1, 3, 1)
        self.one(child("1/2 passed", 0), "FAIL", 1, 1, 0, 1)

    def test_missing_tally(self):
        self.one(child("stopped", 1), "NO RESULT", None, None, 1, 1)
        self.one(child("stopped", 0), "NO RESULT", None, None, 0, 1)

    def test_unnumbered(self):
        self.one(child("ALL PASS", 4), "ERROR rc=4", None, None, 4, 1)
        self.one(child("ALL PASS", 0), "ok", None, None, 0, 0)

    def test_info_alone(self):
        self.one(child("notes", 5), "ERROR rc=5", None, None, 5, 1, info=True)
        self.one(child("notes", 0), "info", None, None, 0, 0, info=True)

    def test_explicit_timeout_code(self):
        self.one(child("1/1 passed", 124), "TIMEOUT", 1, 0, 124, 1)

    def test_expired_wait(self):
        self.one("import time\nprint('1/1 passed', flush=True)\ntime.sleep(60)\n",
                 "TIMEOUT", 1, 0, None, 1, timeout=2)

    def test_no_process(self):
        self.one(None, "ABSENT", None, None, None, 2)
        self.one(child("1/1 passed", 0), "NOTRUN", None, None, None, 2, budget=-1)

    @unittest.skipUnless(os.name == "posix", "POSIX signal exit status")
    def test_signal(self):
        rc = -int(signal.SIGTERM)
        self.one("import os, signal\nprint('1/1 passed', flush=True)\nos.kill(os.getpid(), signal.SIGTERM)\n",
                 "ERROR rc=%d" % rc, 1, 0, rc, 1)


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(SweepExit))
    ran = result.testsRun - len(result.skipped)
    print("SE1: %d/%d passed" % (ran - len(result.errors) - len(result.failures), ran))
    sys.exit(0 if result.wasSuccessful() and ran else 1)
