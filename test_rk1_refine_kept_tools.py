#!/usr/bin/env python3
"""RK1. The refine check lets two kept test tools be, by exact file and exact bytes, and nothing else (A595).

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
    def check(self, extra=None, change=None, untracked=None, git=True):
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
                with patch.multiple(parent, HERE=tmp, LOG=str(log), LOCK=str(log) + ".lock", SUITES=[]), \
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


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(KeptTools))
    failed = {getattr(t, "test_case", t).id() for t, _ in result.failures + result.errors}
    print("RK1: %d/%d passed" % (max(0, result.testsRun - len(failed)), result.testsRun))
    sys.exit(0 if result.testsRun and result.wasSuccessful() else 1)
