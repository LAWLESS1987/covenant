#!/usr/bin/env python3
"""test_hm2_hf_push_reason.py -- HM2. When Hugging Face refuses a push, hf_mirror says WHY.

THE DEFECT (2026-11-09). guarded_push returned only the last 200 characters of git's stderr. When HF's pre-receive
hook refused spiking-experiments, that tail was "[remote rejected] ... (pre-receive hook declined)"; the reason --
"Your push was rejected because it contains binary files", and the offending file names -- sat in the `remote:`
lines above it and was cut. Finding it took a second, instrumented run.

THE GUARD. A refused push's reason carries the server's `remote:` lines (colour codes stripped), so the offending
file names reach whoever reads the log. Pure: git and the opsec scan are faked; nothing touches a network.
"""
from __future__ import annotations

import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))

RESULTS = []

STDERR = ("remote: \x1b[31m-------------------------------------------------\x1b[0m\n"
          "remote: \x1b[31mYour push was rejected because it contains binary files.\x1b[0m\n"
          "remote: \x1b[31mOffending files:\x1b[0m\n"
          "remote: \x1b[31m  - exp16_weights.npz (ref: refs/heads/main)\x1b[0m\n"
          "remote: \x1b[31m-------------------------------------------------\x1b[0m\n"
          "To https://huggingface.co/x/y\n"
          " ! [remote rejected] main -> main (pre-receive hook declined)\n"
          "error: failed to push some refs to 'https://huggingface.co/x/y'\n")


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  -- " + str(detail)[:300]))


class FakeOpsec:
    @staticmethod
    def pre_push(lines, root=None, toks=None, remote=None, say=None):
        return 0


def main():
    import hf_mirror as HM

    def fake_git(args, cfg=()):
        if "ls-remote" in args:
            return True, "", ""
        if "for-each-ref" in args:
            return True, "refs/heads/main " + "a" * 40 + "\n", ""
        if "push" in args:
            return False, "", STDERR
        return True, "", ""

    real = HM._git
    HM._git = fake_git
    try:
        ok, reason = HM.guarded_push("/nowhere", "https://huggingface.co/x/y", opsec=(FakeOpsec, [("x", "y")]))
    finally:
        HM._git = real
    check("HM2.1 a refused push is reported as failed", ok is False, reason)
    check("HM2.2 the reason names the server's cause (binary files)", "binary files" in reason, reason)
    check("HM2.3 the reason names the offending file", "exp16_weights.npz" in reason, reason)
    check("HM2.4 terminal colour codes are stripped", "\x1b[" not in reason, repr(reason))

    passed = sum(1 for _, o, _ in RESULTS if o)
    failed = len(RESULTS) - passed
    print("\nHM2: %d passed, %d failed" % (passed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:                                             # noqa: BLE001
        traceback.print_exc()
        sys.exit(1)
