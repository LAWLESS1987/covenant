"""A510 -- a tower's node starts at boot and is restarted when it stops answering (2026-12-01).

linux/README.md's step 7 said start-at-boot and a watchdog for a tower's own node were "not in this repository
yet"; tower F had both, made by hand. linux/tower_service.sh writes them as user units (tower-node.service,
tower-health.service/.timer), enables nothing at install, refuses where linux/covenant_tower.sh refuses, and its
check restarts the node after 3 misses in a row, at most once every 10 minutes.

Driven both ways:
  * TS1 (where bash and /proc exist) linux/test_tower_service_sh.sh with fake systemctl, loginctl and launcher:
    must end "0 failed".
  * TS2 (same) linux/mutate_tower_service_sh.sh: twelve deliberate breaks of the script (A510's seven, A514's two,
    A531's three for the UNKNOWN status), each must be CAUGHT.
On Windows both are NOT RUN; the CI's Linux lanes run them."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
POSIX = os.name != "nt" and os.path.isdir("/proc/self") and shutil.which("bash")


@unittest.skipUnless(POSIX, "TS1/TS2 need bash and /proc (Linux); NOT RUN here")
class TS1Shell(unittest.TestCase):
    def test_service_suite_passes_against_fakes(self):
        p = subprocess.run(["bash", os.path.join(HERE, "linux", "test_tower_service_sh.sh"), HERE],
                           capture_output=True, text=True, timeout=300, cwd=tempfile.gettempdir())
        tail = (p.stdout + p.stderr)[-2500:]
        self.assertEqual(p.returncode, 0, tail)
        self.assertRegex(p.stdout, r"RESULT: \d+ passed, 0 failed", tail)


@unittest.skipUnless(POSIX, "TS1/TS2 need bash and /proc (Linux); NOT RUN here")
class TS2Mutants(unittest.TestCase):
    def test_every_mutant_is_caught(self):
        p = subprocess.run(["bash", os.path.join(HERE, "linux", "mutate_tower_service_sh.sh"), HERE],
                           capture_output=True, text=True, timeout=900, cwd=tempfile.gettempdir())
        out = p.stdout + p.stderr
        caught = [l for l in out.splitlines() if l.startswith("CAUGHT")]
        self.assertEqual(len(caught), 12, out[-3000:])  # A514 added two to A510's seven; A531 three more (2026-12-07)
        self.assertNotIn("MISSED", out, out[-3000:])
        self.assertNotIn("DID NOT APPLY", out, out[-3000:])


if __name__ == "__main__":
    res = unittest.main(exit=False, verbosity=2).result
    run, bad = res.testsRun, len(res.failures) + len(res.errors)
    print("A510: %d/%d passed, %d skipped" % (run - bad - len(res.skipped), run - len(res.skipped), len(res.skipped)))
    sys.exit(1 if bad else 0)
