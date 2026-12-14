#!/usr/bin/env python3
"""DI1: repeat/failed demo invocations preserve existing evidence bytes.

--as-written SOURCE drives these checks red against the retired helper. All
subprocesses are stubbed; no model, signature or live gate is reached.
"""
import argparse
import importlib.util
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools"))
import complete_false_hold_demo as current


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--as-written", type=Path)
    options = parser.parse_args()
    target = current
    if options.as_written:
        target = SimpleNamespace()
        namespace = {"__name__": "di1_as_written", "__file__": str(ROOT / "tools/complete_false_hold_demo.py")}
        exec(compile(options.as_written.read_text(), str(options.as_written), "exec"), namespace)
        target = SimpleNamespace(**namespace)
        # Functions created by exec use their namespace, not the namespace object's attributes.
        bindings = namespace
    else:
        bindings = current.__dict__
    fixtures = Path(tempfile.mkdtemp(prefix="di1_preserved_"))
    results = []
    for exists in (True, False):
        folder = fixtures / ("existing" if exists else "failed-child")
        if exists:
            folder.mkdir()
            (folder / "driver.stdout").write_bytes(b"ORIGINAL EVIDENCE\n")

        def child(*args, **kwargs):
            folder.mkdir(exist_ok=True)
            (folder / "driver.stdout").write_bytes(b"ORIGINAL EVIDENCE\n")
            return SimpleNamespace(returncode=1, stdout=b"FAILED CHILD OUTPUT\n")

        with patch.dict(bindings, {"FOLDER": folder}), patch.object(target.subprocess, "run", child):
            try:
                target.main()
                refused = False
            except (FileExistsError, AssertionError):
                refused = True
        preserved = (folder / "driver.stdout").read_bytes() == b"ORIGINAL EVIDENCE\n"
        ok = refused and preserved
        results.append(ok)
        print(("PASS " if ok else "FAIL ") + ("existing run" if exists else "failed child") + " preserves prior evidence")
    checker = getattr(target, "require_packet_references", None)
    links_ok = False
    if checker:
        known = "tools/complete_false_hold_demo.py"
        checker([{"entry": "A532", "signed_run_packet": known}])
        try:
            checker([{"entry": "A532", "signed_run_packet": "missing-demo-evidence/never-produced.json"}])
        except FileNotFoundError:
            links_ok = True
    results.append(links_ok)
    print(("PASS " if links_ok else "FAIL ") + "packet reference check accepts an existing file and refuses a missing one")
    print("DI1: %d/%d passed" % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
