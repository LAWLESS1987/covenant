#!/usr/bin/env python3
"""NI1 (A596, closes A448): no suite leaves a nonce in the store it was not told to use.

`covenant_daily_plan.NONCE_STORE` defaults to the operator's real `ops/operator_nonces`. A suite that signs a request
without moving it writes there when somebody runs that suite by hand.

Each suite is RUN here, never read: the default store is pointed at an empty temp folder (COVENANT_NONCE_STORE, the
same default the module would otherwise take from ops/), and the pairs left in it are counted. A suite that isolates
itself leaves none. The real store is never named to a child process.

The suites are found by content, not by a list: every test_*.py that uses covenant_daily_plan and signs or replays a
request. Left out, by name: this file, and the two highway suites (H1 takes minutes; H1 and H2 were measured by hand
on 2026-12-24 and left none).

The other way: a copy of a suite with its isolation taken out must be counted as leaking, or this check proves nothing.

    python test_ni1_nonce_isolation.py
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SIGNS = re.compile(r"_seen_nonces|sign_json_request|sign_headers|decide_locally|verify_signed|X-Operator")
LEFT_OUT = {"test_ni1_nonce_isolation.py", "test_h1_highway.py", "test_h2_update_witness.py"}
RESULTS = []


def check(label, ok, detail=""):
    RESULTS.append(bool(ok))
    print("%s  %s%s" % ("ok  " if ok else "FAIL", label, "" if ok else "  " + str(detail)[-300:]), flush=True)


def signing_suites():
    out = []
    for name in sorted(os.listdir(HERE)):
        if not (name.startswith("test_") and name.endswith(".py")) or name in LEFT_OUT:
            continue
        with open(os.path.join(HERE, name), encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        if "covenant_daily_plan" in text and SIGNS.search(text):
            out.append(name)
    return out


def leaves(path, root):
    """(exit code, pairs left in the default store, output) of one suite run against an empty default store."""
    store = os.path.join(tempfile.mkdtemp(prefix="store_", dir=root), "nonces")
    env = dict(os.environ, COVENANT_NONCE_STORE=store, PYTHONIOENCODING="utf-8",
               PYTHONPATH=os.pathsep.join([HERE] + [p for p in [os.environ.get("PYTHONPATH")] if p]))
    p = subprocess.run([sys.executable, path], cwd=HERE, env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=300)
    pairs = store + ".pairs"
    n = len(os.listdir(pairs)) if os.path.isdir(pairs) else 0
    return p.returncode, n, (p.stdout or "") + (p.stderr or "")


def main():
    root = tempfile.mkdtemp(prefix="ni1_")
    suites = signing_suites()
    known = {"test_a430_run_sha256.py", "test_a432_workshop_read.py", "test_a447_ally_not_operator.py",
             "test_dp1_daily_plan.py", "test_a446_run_refusal_reason.py"}
    check("N1 the search by content finds the five suites known to sign", known <= set(suites), sorted(known - set(suites)))
    for name in suites:
        rc, n, out = leaves(os.path.join(HERE, name), root)
        check("N2 %s passes and leaves nothing in the default store" % name, rc == 0 and n == 0,
              "exit %s, %d pair(s) left: %s" % (rc, n, out[-160:]))
    # The other way: the isolation taken out of a copy, the copy run from a temp folder.
    for name, line in (("test_a430_run_sha256.py", '(DP, "NONCE_STORE", str(self.root / "nonces")),'),
                       ("test_dp1_daily_plan.py", ', patch.object(DP, "NONCE_STORE", os.path.join(td, "nonces"))')):
        with open(os.path.join(HERE, name), encoding="utf-8") as fh:
            text = fh.read()
        copy = os.path.join(root, name)
        with open(copy, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text.replace(line, ""))
        rc, n, out = leaves(copy, root)
        check("N3 %s without its isolation is counted as leaking" % name, text.count(line) == 1 and rc == 0 and n > 0,
              "isolation lines %d, exit %s, %d pair(s): %s" % (text.count(line), rc, n, out[-160:]))
    print("NI1: %d/%d passed" % (sum(RESULTS), len(RESULTS)))
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
