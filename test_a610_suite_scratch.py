#!/usr/bin/env python3
"""A610. A test suite's temp folders go when the suite ends, whoever started it.

148,210 leftovers lay in the laptop's temp folder on 2026-12-24, and a tower's in-memory /tmp was three quarters full of
them. Each case here runs a real child that leaves things behind the way suites do -- plain, read-only, inside a locked
folder, behind a link -- through each of the places that start suites, and looks at the common temp folder afterwards.
No node, model or network.
"""
import contextlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools"))
import covenant_one as C1
import covenant_refine_check as RC
import covenant_scratch as SC
import stage_check as S

#: Leaves what suites leave, says where, and ends the way the case asks (OUT and END are filled in below).
LEAVER = '''
import json, os, stat, sys, tempfile, time
d = tempfile.mkdtemp(prefix="left_")
open(os.path.join(d, "plain"), "w").write("x")
os.makedirs(os.path.join(d, "locked", "deeper"))
for p in ("read_only", "locked/object", "locked/deeper/object"):
    p = os.path.join(d, p); open(p, "w").write("x"); os.chmod(p, stat.S_IREAD)
kept = os.path.join(%(out)r, "kept")
for name, make in (("door", lambda p: os.symlink(%(out)r, p, target_is_directory=True)),
                   ("page", lambda p: os.symlink(kept, p)), ("twin", lambda p: os.link(kept, p))):
    os.mkdir(os.path.join(d, name))         # one link to a locked folder, so that each is what stands in the way
    try: make(os.path.join(d, name, name))
    except OSError: pass                    # Windows makes the first two only for an account that may
if os.name != "nt":
    os.chmod(os.path.join(d, "locked", "deeper"), 0)
    for name in ("locked", "door", "page", "twin"): os.chmod(os.path.join(d, name), 0o500)
json.dump({"left": d, "env": {k: os.environ.get(k) for k in ("TMPDIR", "TEMP", "TMP")},
           "empty": len(os.listdir(tempfile.gettempdir())) == 1}, open(os.path.join(%(out)r, "seen.json"), "w"))
print("LEAVER: 1/1 passed", flush=True)
%(end)s
'''


class SuiteScratch(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp(prefix="a610_")
        self.addCleanup(SC.remove, self.top)
        self.common, self.out, self.here = (os.path.join(self.top, n) for n in ("common", "out", "here"))
        for d in (self.common, self.out, os.path.join(self.here, "logs")):
            os.makedirs(d)
        self.kept = Path(self.out) / "kept"
        self.kept.write_text("mine", encoding="utf-8")
        self.kept.chmod(0o644)
        os.chmod(self.out, 0o755)
        self.modes = self.outside()
        for p in (patch.dict(os.environ, {"TMPDIR": self.common, "TEMP": self.common, "TMP": self.common}),
                  patch.object(tempfile, "tempdir", None)):
            p.start()
            self.addCleanup(p.stop)

    def suite(self, end=""):
        with open(os.path.join(self.here, "test_leaver.py"), "w", encoding="utf-8") as fh:
            fh.write(LEAVER % {"out": self.out, "end": end})
        return "test_leaver.py"

    def outside(self):
        return [stat.S_IMODE(os.stat(p).st_mode) for p in (self.out, self.kept)]

    def gone(self):
        """The suite ran in an empty folder of its own; nothing of it is left; what its link pointed at is untouched."""
        seen = json.loads((Path(self.out) / "seen.json").read_text(encoding="utf-8"))
        own = set(seen["env"].values())
        self.assertEqual(len(own), 1, seen)
        self.assertTrue(seen["empty"], seen)
        self.assertEqual(os.path.dirname(seen["left"]), own.pop())
        self.assertNotEqual(os.path.dirname(seen["left"]), self.common)
        self.assertFalse(os.path.lexists(seen["left"]), seen)
        self.assertEqual(os.listdir(self.common), [])
        self.assertEqual(self.kept.read_text(encoding="utf-8"), "mine")
        self.assertEqual(self.outside(), self.modes)

    def refine(self, **kw):
        log = os.path.join(self.here, "logs", "refine.log")
        with patch.multiple(RC, HERE=self.here, LOG=log, LOCK=log + ".lock", PY=sys.executable,
                            SUITES=[(self.suite(**kw), [])]), \
                patch.object(sys, "argv", ["covenant_refine_check.py"]), contextlib.redirect_stdout(io.StringIO()):
            RC.main()
        return Path(log).read_text(encoding="utf-8")

    def test_the_quarter_hour_check(self):
        self.assertIn("test_leaver=0", self.refine())
        self.gone()

    def test_a_suite_that_fails(self):
        self.assertIn("test_leaver=3", self.refine(end="sys.exit(3)"))
        self.gone()

    def test_a_suite_that_never_ends(self):
        real = subprocess.run

        def short(cmd, **kw):
            return real(cmd, **{**kw, "timeout": 8} if "test_leaver.py" in str(cmd) else kw)

        with patch.object(RC.subprocess, "run", short):
            self.assertIn("test_leaver=timeout", self.refine(end="time.sleep(60)"))
        self.gone()

    def test_the_sweep(self):
        said = []
        with patch.multiple(C1, HERE=self.here, stage=lambda say: self.here):
            C1.phase_sweep(said.append, only=[self.suite()])
        self.gone()

    def test_the_suites_that_run_in_place(self):
        with patch.multiple(C1, HERE=self.here, IN_PLACE=[(self.suite(), 60, "A610")]):
            C1.phase_integrity(lambda line: None)
        self.gone()

    def test_the_check_at_commit(self):
        name = self.suite()
        got = S.check([name], stage=lambda say: self.here, clean=lambda w: None, say=lambda line: None)
        self.assertEqual(got[name], (True, "LEAVER: 1/1 passed"))
        self.gone()

    def test_what_a_killed_starter_left_goes_a_day_later(self):
        """Only what mkdtemp names, only a real folder, only after a day; and the quarter-hour check asks for it."""
        now = time.time()

        def put(name, age, kind="folder"):
            p = os.path.join(self.common, name)
            if kind == "file":
                open(p, "w").close()
            else:
                os.makedirs(os.path.join(p, "deep"))
                with open(os.path.join(p, "deep", "object"), "w") as fh:
                    fh.write("x")
                os.chmod(os.path.join(p, "deep", "object"), stat.S_IREAD)
            os.utime(p, (now - age,) * 2)
            return p

        dead = put(SC.PREFIX + "abcd12_9", SC.DEAD_S + 60)
        stay = [put(SC.PREFIX + "young000", SC.DEAD_S - 600), put("left_abcd1234", SC.DEAD_S * 9),
                put(SC.PREFIX + "his notes", SC.DEAD_S * 9), put(SC.PREFIX + "abcd12345", SC.DEAD_S * 9),
                put(SC.PREFIX + "file0000", SC.DEAD_S * 9, "file")]
        door = os.path.join(self.common, SC.PREFIX + "door0000")
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(self.out, door)
        else:
            os.symlink(self.out, door)
        old = now + SC.DEAD_S * 3                    # seen from then the link and the young one are old too
        with patch.object(RC, "SUITES", []), patch.object(RC, "HERE", self.here), \
                patch.object(RC, "LOG", os.path.join(self.here, "logs", "refine_check.log")), \
                patch.object(RC, "LOCK", os.path.join(self.here, "logs", "refine_check.lock")), \
                contextlib.redirect_stdout(io.StringIO()):
            RC.main()
        self.assertFalse(os.path.exists(dead))
        self.assertEqual([p for p in stay if not os.path.exists(p)], [])
        self.assertEqual(SC.drop_dead(now=old), 1)                             # the young one; never the link
        self.assertTrue(os.path.lexists(door))
        self.assertEqual((self.kept.read_text(encoding="utf-8"), self.outside()), ("mine", self.modes))
        self.assertEqual(SC.drop_dead(os.path.join(self.common, "no such folder")), 0)
        (os.rmdir if os.name == "nt" else os.unlink)(door)

    def test_an_environment_that_is_handed_in_is_kept_and_not_changed(self):
        mine = {"A610_WORD": "kept", "TEMP": "elsewhere"}
        with SC.suite_scratch(mine) as env:
            self.assertEqual(env["A610_WORD"], "kept")
            self.assertEqual(os.listdir(env["TEMP"]), [])
            folder = env["TEMP"]
        self.assertFalse(os.path.exists(folder))
        self.assertEqual(mine, {"A610_WORD": "kept", "TEMP": "elsewhere"})

    def test_no_room_for_a_folder_does_not_stop_the_suite(self):
        with patch.object(SC.tempfile, "mkdtemp", side_effect=OSError("no space left")):
            with SC.suite_scratch({"TEMP": "as before"}) as env:
                self.assertEqual(env, {"TEMP": "as before"})

    def test_a_file_still_held_open_never_raises(self):
        with SC.suite_scratch() as env:
            held = open(os.path.join(env["TEMP"], "held"), "w")
        held.close()
        SC.remove(env["TEMP"])
        SC.remove(env["TEMP"])                      # and once more, when it is already gone
        self.assertFalse(os.path.exists(env["TEMP"]))

    @unittest.skipUnless(os.name == "nt", "a junction is a Windows link")
    def test_a_junction_is_never_followed(self):
        import _winapi
        with SC.suite_scratch() as env:
            _winapi.CreateJunction(self.out, os.path.join(env["TEMP"], "door"))
        self.assertEqual(self.kept.read_text(encoding="utf-8"), "mine")

    def test_the_ledger_reading_leaves_no_copy(self):
        import covenant_highway as H
        H._verify_chain_text("")
        self.assertEqual(os.listdir(self.common), [])


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(SuiteScratch))
    failed = {getattr(t, "test_case", t).id() for t, _ in result.failures + result.errors}
    print("A610: %d/%d passed" % (max(0, result.testsRun - len(failed)), result.testsRun))
    sys.exit(0 if result.testsRun and result.wasSuccessful() else 1)
