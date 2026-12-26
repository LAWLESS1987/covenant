#!/usr/bin/env python3
"""covenant_scratch.py -- one temp folder per test suite, gone when the suite ends (A610, 2026-12-24).

A suite makes its temp folders with tempfile.mkdtemp() and most never remove them. Each is small; nobody counted them.
On 2026-12-24 the laptop's temp folder held 148,210 items, 38,646 of them from that day. A tower keeps /tmp in memory:
there the check that runs every fifteen minutes adds about 3,570 a day, and they had filled 3.0 of its 3.9 GB.

The repair is where suites are STARTED, not in the hundreds of places that make a folder: whoever starts a suite gives it
an empty temp folder of its own and removes that one folder when the suite is over. Used by covenant_one.py (the sweep
and the in-place suites), covenant_refine_check.py and tools/stage_check.py. A suite started by hand still uses the
common folder. A starter that is killed leaves its folder; the quarter-hour check removes such folders a day later.
Guard: test_a610_suite_scratch.py.
"""
from __future__ import annotations

import contextlib
import os
import re
import shutil
import stat
import sys
import tempfile
import time

PREFIX = "cvt_"          # short: a suite's own paths come after it, and Windows still counts characters
DEAD_S = 86400           # no suite runs for a day: the longest limit anywhere is an hour
_OURS = re.compile(re.escape(PREFIX) + r"[a-z0-9_]{8}\Z")       # exactly what mkdtemp makes of the prefix


def remove(folder):
    """Remove folder and what is in it. Never raises, and never follows a link out of it.

    Windows refuses to delete a read-only file, and git writes its objects read-only; elsewhere a folder without write
    permission keeps what is in it. So what stood in the way is unlocked and the folder is gone through again. What a
    program still holds open stays where it is."""
    top = os.path.abspath(folder)

    def unlock(_func, path, _exc):
        # Off Windows only folders are touched: a file's own mode never stops its removal, and a hard link shares it.
        for p in (os.path.dirname(path), path):
            if os.path.abspath(p).startswith(top) and not os.path.islink(p) and (os.name == "nt" or os.path.isdir(p)):
                try:
                    os.chmod(p, stat.S_IRWXU)
                except OSError:
                    pass

    handler = "onexc" if sys.version_info >= (3, 12) else "onerror"
    for _ in range(3):
        if not os.path.isdir(top):
            return
        try:
            shutil.rmtree(top, **{handler: unlock})
        except OSError:
            pass


def drop_dead(root=None, now=None):
    """Remove the folders whose starter was killed before it could: ours by name, real folders, untouched for a day.
    Returns how many. The idea came from the session on tower H (2026-12-24)."""
    now = time.time() if now is None else now
    try:
        with os.scandir(root or tempfile.gettempdir()) as entries:
            found = [e.path for e in entries if _OURS.match(e.name)]
    except OSError:
        return 0
    gone = 0
    for path in found:
        try:
            st = os.lstat(path)
        except OSError:
            continue
        if stat.S_ISDIR(st.st_mode) and now - st.st_mtime > DEAD_S:      # lstat: a link is never a folder here
            remove(path)
            gone += not os.path.lexists(path)
    return gone


@contextlib.contextmanager
def suite_scratch(env=None):
    """The environment for one suite: env (or this process's own) with an empty temp folder of its own, removed after.

    Only the folder made here is removed, by the path mkdtemp gave. If none can be made the suite runs as it always did."""
    env = dict(os.environ if env is None else env)
    try:
        folder = tempfile.mkdtemp(prefix=PREFIX)
    except OSError:
        yield env
        return
    env.update(TMPDIR=folder, TEMP=folder, TMP=folder)       # the three names tempfile, Windows and shells read
    try:
        yield env
    finally:
        remove(folder)
