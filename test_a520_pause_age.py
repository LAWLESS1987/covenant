#!/usr/bin/env python3
"""A520: a standing pause's age printed as "-0.0 h" on Windows, failing G7.9 on CI twice (PR #147, 2026-12-02).

covenant_pause.report() computed the age as time.time() minus the pause file's mtime. A file's timestamp can land a
little AFTER the clock reading that follows it (filesystem timestamp granularity, clock adjustment), so a pause read
straight after it was made had a tiny negative age, formatted "-0.0". G7.9 rightly expects a non-negative age. The fix
clamps the age at zero in the code; the test is not changed.

This suite makes the case deterministic: it puts the pause file's mtime two seconds in the future, which is what the
CI race produces by chance, and checks the reported age.
"""
import os
import re
import sys
import tempfile
import time

TMP = tempfile.mkdtemp(prefix="a520_pause_")
os.environ["COVENANT_PAUSE_DIR"] = TMP
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import covenant_pause as P  # noqa: E402

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else "  -- " + str(detail)))
    passed, failed = passed + bool(ok), failed + (not ok)


P.pause("nightly", "a520 probe")
path = os.path.join(TMP, "nightly")
now = time.time()
os.utime(path, (now + 2.0, now + 2.0))          # the file stamped after the clock reading: the CI race, on purpose
_, infos = P.report()
line = next((i for i in infos if i.startswith("paused: nightly")), "")
check("A520.1 a pause stamped slightly in the future reports a non-negative age",
      re.match(r"paused: nightly for \d+\.\d h -- ", line) is not None, line[:80])
check("A520.2 no negative zero", "-0.0" not in line, line[:80])

os.utime(path, (now - 7200.0, now - 7200.0))    # an ordinary two-hour-old pause still reads as two hours
_, infos = P.report()
line = next((i for i in infos if i.startswith("paused: nightly")), "")
check("A520.3 an ordinary old pause still reports its real age (2.0 h)", " for 2.0 h -- " in line, line[:80])

P.resume("nightly")
print("A520: %d/%d passed" % (passed, passed + failed))
sys.exit(1 if failed else 0)
