#!/usr/bin/env python3
"""test_hm3_snapshot_bytes.py -- HM3. A Hugging Face snapshot holds the committed bytes, not this PC's line endings.

THE DEFECT (2026-11-09). hf_mirror cloned the snapshot checkout with the machine's global git config, where
core.autocrlf=true, so every LF text file reached HF with CRLF: spiking-experiments' exp17_out.txt was 8,692 bytes
on GitHub and 8,780 on HF (88 CRs added). The text read the same; the files were not the published files.

THE GUARD. snapshot_clone_args() is run for real: a local repo with an LF file is cloned under a GLOBAL config
that sets core.autocrlf=true (GIT_CONFIG_GLOBAL), and the checked-out bytes must equal the committed bytes. The
same clone with the old argv (no -c overrides) must come out CRLF, so the test is shown able to fail.
Needs only git; no network.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))

RESULTS = []
BODY = b"line one\nline two\nline three\n"


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  -- " + str(detail)[:300]))


def git(args, cwd=None, env=None):
    return subprocess.run(["git"] + args, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")


def main():
    import hf_mirror as HM
    tmp = tempfile.mkdtemp(prefix="hm3-")
    src = os.path.join(tmp, "src")
    os.makedirs(src)
    clean_env = dict(os.environ, GIT_CONFIG_GLOBAL=os.path.join(tmp, "empty.gitconfig"))
    open(clean_env["GIT_CONFIG_GLOBAL"], "w").close()
    git(["init", "-q"], cwd=src, env=clean_env)
    with open(os.path.join(src, "log.txt"), "wb") as f:
        f.write(BODY)
    git(["add", "log.txt"], cwd=src, env=clean_env)
    git(["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "x"], cwd=src, env=clean_env)

    crlf_global = os.path.join(tmp, "crlf.gitconfig")
    with open(crlf_global, "w") as f:
        f.write("[core]\n\tautocrlf = true\n")
    env = dict(os.environ, GIT_CONFIG_GLOBAL=crlf_global)
    url = "file:///" + src.replace("\\", "/").lstrip("/")

    old = os.path.join(tmp, "old")
    r = subprocess.run(["git", "-c", "http.extraHeader=x", "clone", "--depth", "1", url, old], env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    old_bytes = open(os.path.join(old, "log.txt"), "rb").read() if r.returncode == 0 else b""
    check("HM3.0 the old argv under a CRLF global does produce CRLF (the test can fail)", b"\r\n" in old_bytes,
          (r.returncode, r.stderr[-200:], old_bytes[:40]))

    new = os.path.join(tmp, "new")
    r = subprocess.run(HM.snapshot_clone_args("http.extraHeader=x", url, new), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    check("HM3.1 snapshot_clone_args clones", r.returncode == 0, r.stderr[-300:])
    new_bytes = open(os.path.join(new, "log.txt"), "rb").read() if r.returncode == 0 else b""
    check("HM3.2 the snapshot checkout holds the committed bytes", new_bytes == BODY, new_bytes[:60])

    passed = sum(1 for _, o, _ in RESULTS if o)
    failed = len(RESULTS) - passed
    print("\nHM3: %d passed, %d failed" % (passed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:                                             # noqa: BLE001
        traceback.print_exc()
        sys.exit(1)
