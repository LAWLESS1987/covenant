#!/usr/bin/env python3
"""Run DG1 exactly as written against the guard exactly as written (both at 14c54444), kept runnable for history.

The first guard and DG1 are retracted (A565-GUARD-NOTHING-LOST-2026-12-18): DG1 passed while the guard could lose work,
because DG1 assumed an old folder's age covered its contents (old parent, fresh child) and never planted an ignored
file, a deep repository or a stale tracking ref. This runner keeps those checks runnable, so the history can be
re-measured: it loads the as-written guard under the name the as-written DG1 imports, then executes DG1 unchanged.
It touches only DG1's own disposable fixtures. DG2 (test_dg2_disk_guard.py) runs it and expects DG1's own 10/10.

    python ops/disk_guard_2026-12-18/run_as_written_dg1.py
"""
import importlib.util
import os
import sys
from importlib.machinery import SourceFileLoader

HERE = os.path.dirname(os.path.abspath(__file__))
GUARD = os.path.join(HERE, "disk_guard.py.as-written-14c54444")
DG1 = os.path.join(HERE, "test_dg1_disk_guard.py.as-written-14c54444")

loader = SourceFileLoader("disk_guard", GUARD)
spec = importlib.util.spec_from_loader("disk_guard", loader)
mod = importlib.util.module_from_spec(spec)
loader.exec_module(mod)
sys.modules["disk_guard"] = mod
with open(DG1, encoding="utf-8") as fh:
    code = compile(fh.read(), DG1, "exec")
exec(code, {"__file__": DG1, "__name__": "__main__"})
