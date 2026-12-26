#!/usr/bin/env python3
"""RK1. The refine check lets two kept test tools be, by exact file and exact bytes, and nothing else (A595); and what it
finds is read by the road (refine_check_red, 2026-12-24).

The check looks for a sabotage left behind: any tracked .py holding the marker word (A73). Since 2026-12-13 it was red
every fifteen minutes for a kept test tool that holds the word because planting faults is its job. A check that is
always red hides the real one. The list is exact: a path and the sha256 of the file with LF line endings.

Each case runs the real parent on a small git repository of its own. No suite, node, model or network.
"""
import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import covenant_refine_check as parent

ROOT = Path(__file__).resolve().parent
WORD = "MUT" + "ANT"            # put together here, so that this file does not match the check it tests
A547 = "ops/a547_tmp_guard_2026-12-13/mutate.py"
A584 = "ops/a584_field_practice_2026-12-23/mutate.py"


class KeptTools(unittest.TestCase):
    def check(self, extra=None, change=None, untracked=None, git=True, suites=()):
        """Run the parent over both kept tools plus `extra`. Returns (exit code, log text)."""
        files = {rel: (ROOT / rel).read_bytes() for rel in (A547, A584)}
        files["covenant_fine.py"] = b"x = 1\n"
        files.update(extra or {})
        for rel, edit in (change or {}).items():
            files[rel] = edit(files[rel])
        with tempfile.TemporaryDirectory(prefix="rk1_") as tmp:
            for rel, data in {**files, **(untracked or {})}.items():
                (Path(tmp) / rel).parent.mkdir(parents=True, exist_ok=True)
                (Path(tmp) / rel).write_bytes(data)
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            with patch.dict(os.environ, env, clear=True):
                if git:
                    for cmd in (["init", "-q"], ["-c", "core.autocrlf=false", "add", "--", *files]):
                        subprocess.run(["git", *cmd], cwd=tmp, check=True, capture_output=True)
                log = Path(tmp) / "logs" / "refine.log"
                with patch.multiple(parent, HERE=tmp, LOG=str(log), LOCK=str(log) + ".lock", SUITES=list(suites)), \
                        patch.object(sys, "argv", ["covenant_refine_check.py"]), \
                        contextlib.redirect_stdout(io.StringIO()):
                    code = parent.main()
                return code, log.read_text(encoding="utf-8")

    def red(self, name, **kw):
        code, text = self.check(**kw)
        self.assertEqual(code, 1, text)
        self.assertIn("no_stray_mutation=1", text)
        self.assertIn(name, text.split("MUTATION LEFT IN TREE: ", 1)[1])
        return text

    def test_green_with_both_kept_tools(self):
        for ending in (lambda b: b, lambda b: b.replace(b"\n", b"\r\n")):       # a checkout may use either ending
            code, text = self.check(change={A547: ending, A584: ending})
            self.assertEqual(code, 0, text)
            self.assertIn("no_stray_mutation=0", text)
            self.assertIn("scanned=3", text)

    def test_red_for_the_word_in_any_other_file(self):
        marked = ("# " + WORD + "\npass\n").encode()
        kept, kept2 = (ROOT / A547).read_bytes(), (ROOT / A584).read_bytes()
        for rel, data in (("covenant_trader.py", marked),
                          ("ops/other.py", marked),
                          ("ops/a547_tmp_guard_2026-12-13/second.py", marked),      # beside a kept tool
                          ("ops/a999_new_2026-12-24/mutate.py", marked),            # the same name elsewhere
                          ("ops/a999_new_2026-12-24/mutate.py", kept),              # even the same bytes elsewhere
                          ("ops/a999_new_2026-12-24/mutate.py", kept2),             # of either tool: they share a name
                          ("mutate.py", kept), ("mutate.py", kept2)):
            with self.subTest(rel=rel, copy={kept: "a547", kept2: "a584"}.get(data)):
                text = self.red(rel, extra={rel: data})
                self.assertNotIn(A584, text)

    def test_red_when_a_kept_file_changes(self):
        for rel in (A547, A584):
            for label, edit in (("one byte more", lambda b: b + b" "),
                                ("a line added", lambda b: b + b"import os\n"),
                                ("one letter", lambda b: b.replace(b"sys.exit", b"sys.exiT", 1)),
                                ("the word taken out", lambda b: b.replace(WORD.encode(), b"X")),
                                ("a lone CR", lambda b: b.replace(b"\n", b"\r", 1)),
                                ("emptied", lambda b: b"")):
                with self.subTest(rel=rel, label=label):
                    self.assertIn("bytes changed", self.red(rel, change={rel: edit}))

    def test_its_line_is_written_before_the_task_ends_it(self):
        """A run that the scheduler ends at ten minutes writes nothing (2026-12-24 23:43): a late suite gets what is left."""
        real, fine = subprocess.run, ("covenant_fine.py", [])

        def slow(suites, cleanup=0):
            """Each suite needs 250 s of a clock that only it moves, and the clean-up before them. Returns the limits given,
            the exit code and the log."""
            clock, given = [1000.0], []

            def clean():
                clock[0] += cleanup

            def run(cmd, **kw):
                if cmd[0] != parent.PY:
                    return real(cmd, **kw)                              # git, for the look for the marker word
                given.append(kw["timeout"])
                clock[0] += min(250, given[-1])
                if given[-1] < 250:
                    raise subprocess.TimeoutExpired(cmd, given[-1])
                return subprocess.CompletedProcess(cmd, 0, "", "")
            with patch.object(parent.subprocess, "run", run), patch.object(parent.time, "monotonic", lambda: clock[0]), \
                    patch.object(parent, "drop_dead", clean):
                return (given, *self.check(suites=suites))
        given, code, text = slow([fine] * 2)                            # slow, and green as before
        self.assertEqual((given, code), ([300, 290], 0), text)
        given, code, text = slow([fine] * 5)
        self.assertEqual((given, code), ([300, 290, 40], 1), text)
        self.assertIn("RED: covenant_fine.py rc=timeout; covenant_fine.py not reached; covenant_fine.py not reached\n", text)
        self.assertIn("no_stray_mutation=0", text)                      # the look that matters most is always taken
        given, code, text = slow([fine] * 2, cleanup=200)               # what the clean-up takes, the suites do not get
        self.assertEqual((given, code), ([300, 90], 1), text)
        self.assertLessEqual(parent.END_S, 600 - 60)

    def test_a_backup_beside_a_kept_tool_is_still_red(self):
        self.red("mutate.py.mutbak", untracked={A547 + ".mutbak": b"x"})

    def test_without_git_the_smaller_look_is_still_said_and_still_red(self):
        code, text = self.check(git=False)
        self.assertEqual(code, 0, text)
        self.assertIn("-listdir", text)
        self.red("covenant_trader.py", git=False, extra={"covenant_trader.py": WORD.encode()})

    def test_the_list_is_exact_and_current(self):
        self.assertEqual(set(parent.KEPT_TOOLS), {A547, A584})
        for rel, pin in parent.KEPT_TOOLS.items():
            self.assertRegex(rel, r"^[\w./-]+\.py$")                # a file, never a folder or a pattern
            self.assertRegex(pin, r"^[0-9a-f]{64}$")
            self.assertIn(WORD.encode(), (ROOT / rel).read_bytes(), "a listed file that no longer needs it")


class TheRoadReadsIt(unittest.TestCase):
    """1,056 red runs in a row were read by nobody. The log lines here have the form covenant_refine_check.py writes."""
    T0 = 1782000000                                                 # any whole minute

    def state(self, reds, age=300, log=True, tasks=()):
        """The detector's reading over runs 15 minutes apart; each item is what was red in that run ("" = green)."""
        import time
        import covenant_highway as H
        text = ""
        for i, red in enumerate(reds):
            t = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.T0 - 900 * (len(reds) - 1 - i)))
            text += "%s  %-5s  a=0  b=1  scanned=9  suites=2/9\n" % (t, "RED" if red else "GREEN")
            text += "    RED: %s\n" % red if red else ""
        with tempfile.TemporaryDirectory(prefix="rk1_") as tmp:
            path = os.path.join(tmp, "refine_check.log")
            if log:
                Path(path).write_text(text, encoding="utf-8")
            r = H.detect_refine_check_red(path=path, now=self.T0 + age, tasks=tasks)
        return r["state"], r["measured"].get("red")

    def test_an_hour_of_the_same_red_is_present_and_named(self):
        left = "MUTATION LEFT IN TREE: covenant_trader.py"
        self.assertEqual(self.state([""] * 3 + [left] * 4), ("PRESENT", ["MUTATION LEFT IN TREE"]))
        self.assertEqual(self.state([left, left + "; b.py rc=1", left, "b.py rc=timeout; " + left])[1], ["MUTATION LEFT IN TREE"])
        self.assertEqual(self.state(["b.py rc=1", "b.py rc=timeout", "b.py MISSING", "b.py rc=1"]), ("PRESENT", ["b.py"]))

    def test_a_red_run_that_passes_is_not(self):
        for reds in ([""] * 4, ["b.py rc=1", "", "", ""], ["", "", "", "b.py rc=1"], ["b.py rc=1"] * 3 + [""],
                     [""] + ["b.py rc=1"] * 3, ["a.py rc=1", "b.py rc=1", "a.py rc=1", "b.py rc=1"]):
            self.assertEqual(self.state(reds), ("ABSENT", []), reds)

    def test_a_suite_that_hangs_or_is_not_reached_is_the_same_red(self):
        self.assertEqual(self.state(["b.py rc=timeout", "b.py not reached"] * 2), ("PRESENT", ["b.py"]))

    def test_started_and_silent_is_present(self):
        """The scheduler starts it every quarter of an hour, and its newest line stays the same."""
        import covenant_highway as H
        start = lambda k: [{"name": "CovenantRefineCheck", "last_run": self.T0 + 900 * k},                                 # noqa: E731
                           {"name": "CovenantGuard", "last_run": self.T0 + 120 * (k + 1)}]             # another job's starts are not its own
        with patch.dict(H._refine_starts, clear=True):
            got = [self.state([""] * 4, age=900 * k + 30, tasks=start(k)) for k in (0, 1, 1, 2, 3, 4, 5)]
        self.assertEqual([s for s, _ in got], ["ABSENT"] * 6 + ["PRESENT"])
        self.assertEqual(got[-1][1], ["it ran 4 times and wrote no line"])
        with patch.dict(H._refine_starts, clear=True):                  # after a night asleep: one start, then its line
            self.assertEqual(self.state([""] * 4, age=9 * 3600, tasks=start(36))[0], "UNKNOWN")

    def test_no_reading_is_not_a_clear_one(self):
        self.assertEqual(self.state(["b.py rc=1"] * 3)[0], "UNKNOWN")               # too short
        self.assertEqual(self.state([""] * 4, age=3 * 3600)[0], "UNKNOWN")          # old: the laptop slept, or the task is dead
        self.assertEqual(self.state([], log=False)[0], "UNKNOWN")                   # another machine

    def test_the_road_runs_it(self):
        import covenant_highway as H
        self.assertIs(H.DETECTORS["refine_check_red"], H.detect_refine_check_red)


if __name__ == "__main__":
    load = unittest.defaultTestLoader.loadTestsFromTestCase
    result = unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([load(KeptTools), load(TheRoadReadsIt)]))
    failed = {getattr(t, "test_case", t).id() for t, _ in result.failures + result.errors}
    print("RK1: %d/%d passed" % (max(0, result.testsRun - len(failed)), result.testsRun))
    sys.exit(0 if result.testsRun and result.wasSuccessful() else 1)
