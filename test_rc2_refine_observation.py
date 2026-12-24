#!/usr/bin/env python3
"""RC2. Exercise the scheduled parent in isolation. Never run the real child."""
import ast
import contextlib
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import covenant_refine_check as parent


CHILD = "covenant_ambassador.py"
TAG = "am31_failure_text_seen=1"
PRIVATE = b"private-canary"
FORMAT = (b"FAIL  AM31 the selftest left ops/judged_by_student.jsonl untouched "
          b"(12 -> 13 bytes)  PATH\n\nAMBASSADOR: 9/10 passed\n")


class Observation(unittest.TestCase):
    def run_parent(self, output, *, rc=1, tag=False, name=CHILD, err=PRIVATE,
                   timeout=False, previous=False, args=None):
        with tempfile.TemporaryDirectory(prefix="private-canary-") as root:
            here = Path(root)
            log = here / "logs" / "result"
            lock = here / "logs" / "lock"
            audit = str(here / "ops" / "judged_by_student.jsonl")[:160].encode()
            suites = [(name, ["--selftest"] if args is None else args)]
            if previous:
                suites.insert(0, ("other.py", []))
            for file, _ in suites:
                (here / file).touch()

            def invoke(cmd, **kw):
                if cmd[0] == "git":
                    files = name if cmd[1] == "ls-files" else ""
                    return subprocess.CompletedProcess(cmd, 0, files, "")
                self.assertTrue(kw["capture_output"])
                self.assertEqual(kw["timeout"], 300)
                if previous and cmd[1].endswith("other.py"):
                    return subprocess.CompletedProcess(cmd, 1, FORMAT.replace(b"PATH", audit), err)
                if timeout:
                    raise subprocess.TimeoutExpired(cmd, 300, output=FORMAT.replace(b"PATH", audit))
                stdout = output.replace(b"PATH", audit)
                return subprocess.CompletedProcess(cmd, rc, stdout, err.replace(b"PATH", audit))

            with patch.multiple(parent, HERE=root, LOG=str(log), LOCK=str(lock), SUITES=suites), \
                    patch.object(parent.subprocess, "run", side_effect=invoke), \
                    patch.object(sys, "argv", ["runner"]), \
                    contextlib.redirect_stdout(io.StringIO()) as captured:
                self.assertEqual(parent.main(), int(bool(rc or previous or timeout)))
                result = log.read_text(encoding="utf8")
                self.assertEqual(captured.getvalue(), result)
                self.assertFalse(lock.exists())
                self.assertNotIn("private-canary", result)
                self.assertNotIn("judged_by_student", result)
                self.assertNotIn("12 -> 13", result)
                self.assertNotIn("AMBASSADOR:", result)
                self.assertEqual(result.count(TAG), int(tag))
                code = "timeout" if timeout else str(rc)
                self.assertIn(name[:-3] + "=" + code + "  ", result)
                if rc or timeout:
                    self.assertIn(name + " rc=" + code, result)
                if name == CHILD and not timeout:
                    old = re.match(r"^\S+\s+(RED|GREEN)\s+.*?\bcovenant_ambassador=(\d+)\b", result)
                    self.assertEqual(old.groups(), ("RED" if rc else "GREEN", str(rc)))
                # --status reads historical entries and the new record without invoking a suite.
                history = "archived  RED    covenant_ambassador=1\n    RED: covenant_ambassador.py rc=1\n"
                with log.open("a", encoding="utf8") as fh:
                    fh.write(history)
                with patch.object(sys, "argv", ["runner", "--status"]), \
                        contextlib.redirect_stdout(io.StringIO()) as status:
                    self.assertEqual(parent.main(), 0)
                self.assertEqual(status.getvalue(), result + history)

    def test_terminal_failure(self):
        self.run_parent(FORMAT, tag=True)
        self.run_parent(FORMAT.replace(b"\n", b"\r\n"), tag=True)
        self.run_parent(FORMAT.replace(b"12 -> 13", b"12 -> 0"), tag=True)

    def test_mixed_failures_and_final_result(self):
        other = b"FAIL  OTHER private-canary\n"
        self.run_parent(other + FORMAT.replace(b"9/10", b"8/10"), tag=True)
        passed = FORMAT.replace(b"FAIL  ", b"ok    ").replace(b"12 -> 13", b"12 -> 12")
        self.run_parent(FORMAT + passed)
        self.run_parent(passed + FORMAT, tag=True)
        # The real printer omits the detail path on a passing check.
        actual_pass = passed.replace(b"  PATH", b"")
        self.run_parent(other + actual_pass)
        self.run_parent(actual_pass + FORMAT, tag=True)
        self.run_parent(FORMAT + FORMAT, tag=True)

    def test_wrong_origin(self):
        self.run_parent(FORMAT, rc=0)
        self.run_parent(FORMAT, rc=2)
        self.run_parent(FORMAT, args=["--other"])
        self.run_parent(FORMAT, name="other.py")
        self.run_parent(b"", err=FORMAT)
        self.run_parent(b"", previous=True, timeout=True)

    def test_no_inference_from_suspicious_or_partial_text(self):
        for out in (b"", b"prefix " + FORMAT, FORMAT[:-1], FORMAT + b"\n",
                    FORMAT.replace(b"\n\n", b"\n"), FORMAT.replace(b"\n\n", b"\r\n\n"),
                    FORMAT.replace(b"PATH", PRIVATE), FORMAT.replace(b"FAIL", b"FAILURE"),
                    FORMAT.replace(b"AMBASSADOR", b"OTHER"), FORMAT + b"junk\n",
                    b"x" * 5000 + FORMAT):
            with self.subTest(length=len(out)):
                self.run_parent(out)

    def test_numeric_boundaries(self):
        for field in (b"12 -> 12", b"-1 -> 0", b"1 -> -1", b"1 -> 02", b"+1 -> 0",
                      b"1 -> 9223372036854775808", b"1 -> " + b"8" * 5000):
            self.run_parent(FORMAT.replace(b"12 -> 13", field))
        for tally in (b"0/0", b"10/10", b"11/10", b"09/10", b"-1/10", b"1/2/3", b"1/1x"):
            self.run_parent(FORMAT.replace(b"9/10", tally))

    def test_binary_noise_and_tail_boundary(self):
        self.run_parent(b"\xff" * 9000 + b"\n" + FORMAT, tag=True, err=b"\xff")
        self.run_parent(FORMAT.replace(b"12", b"\xff"))

    def test_same_length_impostors(self):
        self.run_parent(FORMAT.replace(b"AM31", b"AM32"))
        # Keep every byte position unchanged, including the size delimiter.
        self.run_parent(FORMAT.replace(b"bytes)", b"BYTES)"))
        self.run_parent(FORMAT.replace(b"passed", b"PASSED"))

    def test_observer_error_cannot_short_circuit_next_suite(self):
        with tempfile.TemporaryDirectory() as root:
            log = os.path.join(root, "log")
            lock = os.path.join(root, "lock")
            suites = [(CHILD, ["--selftest"]), ("later.py", [])]
            for file, _ in suites:
                (Path(root) / file).touch()

            def invoke(cmd, **kw):
                if cmd[0] == "git":
                    return subprocess.CompletedProcess(cmd, 0, CHILD if cmd[1] == "ls-files" else "")
                return subprocess.CompletedProcess(cmd, int(cmd[1].endswith(CHILD)), b"", PRIVATE)

            with patch.multiple(parent, HERE=root, LOG=log, LOCK=lock, SUITES=suites), \
                    patch.object(parent, "_am31_failure_text_seen",
                                 side_effect=RuntimeError("private-canary"), create=True) as observe, \
                    patch.object(parent.subprocess, "run", side_effect=invoke), \
                    patch.object(sys, "argv", ["runner"]), \
                    contextlib.redirect_stdout(io.StringIO()) as captured:
                self.assertEqual(parent.main(), 1)
            observe.assert_called_once()
            self.assertFalse(os.path.exists(lock))
            text = Path(log).read_text(encoding="utf8")
            self.assertEqual(text, captured.getvalue())
            self.assertIn("  later=0  ", text)
            self.assertIn("RED: " + CHILD + " rc=1", text)
            self.assertNotIn(TAG, text)
            self.assertNotIn("private-canary", text)

    def real_child_ending(self, before, after):
        """Run the ambassador's own last check and tally, lifted from its source. Returns (its printed bytes, exit code).

        Every fixture above is this suite's copy of the wording. This one is the child's: relabel AM31, add a check
        after it, or reword the tally, and the parent stops recognising it. The rest of the selftest is not run."""
        source = (Path(parent.__file__).parent / CHILD).read_text(encoding="utf-8")
        functions = {n.name: n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef)}
        printer = [n for n in functions["selftest"].body if isinstance(n, ast.FunctionDef) and n.name == "check"]
        body = functions["_selftest_body"].body
        last = [i for i, n in enumerate(body) if any(isinstance(c, ast.Constant) and str(c.value).startswith("AM31 ")
                                                     for c in ast.walk(n))]
        self.assertEqual((len(printer), len(last)), (1, 1), "the child's last check has moved")
        wrapper = ast.parse("def ending(ok, say, _real_audit, _real_audit_size):\n    pass").body[0]
        wrapper.body = printer + body[last[0] - 1:]         # from the size reading before AM31 to the return
        namespace = {"os": os}
        exec(compile(ast.fix_missing_locations(ast.Module([wrapper], [])), CHILD, "exec"), namespace)
        printed = []
        with tempfile.TemporaryDirectory() as root:
            audit = Path(root) / "ops" / "judged_by_student.jsonl"
            audit.parent.mkdir()
            audit.write_bytes(b"x" * after)
            code = namespace["ending"]([True] * 9, printed.append, str(audit), before)
        return "".join(line + "\n" for line in printed).encode("utf-8"), code, str(audit)

    def test_the_real_childs_own_wording(self):
        out, code, audit = self.real_child_ending(12, 13)
        self.assertEqual(code, 1)
        self.assertTrue(parent._am31_failure_text_seen(out, audit), out)
        self.assertTrue(parent._am31_failure_text_seen(out.replace(b"\n", b"\r\n"), audit), out)
        out, code, audit = self.real_child_ending(13, 13)
        self.assertEqual(code, 0)
        self.assertFalse(parent._am31_failure_text_seen(out, audit), out)
        # The parent names the audit file itself. It must be the one the child measures.
        import covenant_judge_defer
        self.assertEqual(os.path.normcase(covenant_judge_defer.AUDIT_PATH),
                         os.path.normcase(os.path.join(parent.HERE, "ops", "judged_by_student.jsonl")))

    def test_real_child_and_guarded_log(self):
        # Real binary pipes exercise decoding and distinguish stdout from stderr.
        with tempfile.TemporaryDirectory(prefix="private-canary-") as root:
            here = Path(root)
            log = here / "logs" / "results"
            path = str(here / "ops" / "judged_by_student.jsonl")[:160].encode()
            child = here / CHILD
            child.write_text("import sys\nsys.stderr.buffer.write(b'private-canary')\n"
                             "sys.stdout.buffer.write(%r)\nraise SystemExit(1)\n" %
                             (b"\xff\n" + FORMAT.replace(b"PATH", path)), encoding="utf8")
            with patch.multiple(parent, HERE=root, LOG=str(log), LOCK=str(here / "lock"),
                                SUITES=[(CHILD, ["--selftest"])], PY=sys.executable), \
                    patch.object(sys, "argv", ["runner"]), \
                    contextlib.redirect_stdout(io.StringIO()) as captured:
                self.assertEqual(parent.main(), 1)
            result = log.read_text(encoding="utf8")
            self.assertEqual(result, captured.getvalue())
            self.assertNotIn("private-canary", result)
            self.assertIn("RED: " + CHILD + " rc=1", result)
            self.assertEqual(result.count(TAG), 1)


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Observation))
    n = result.testsRun
    # RC2-SUBTEST-TALLY-2026-12-16. Count failed methods once, as in A430.
    # A class fixture error can occur before a single method starts.
    failed = {getattr(t, "test_case", t).id() for t, _ in result.failures + result.errors}
    print("RC2: %d/%d passed" % (max(0, n - len(failed)), n))
    sys.exit(0 if n and result.wasSuccessful() else 1)
