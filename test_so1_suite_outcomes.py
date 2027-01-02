#!/usr/bin/env python3
"""SO1 (A666, 2027-01-02). Why a suite was not clean is still known after the next run.

The runner kept a suite's output only for the latest run, so the reason of an older failure was gone. It now writes one
line per suite and run into logs/, with the last lines of output when the suite was not clean. Driven here through the
real phase_sweep on three small suites: one clean, one with a failed check, one that runs out of its time."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_one as ONE  # noqa: E402

R = []


def check(name, cond, detail=None):
    R.append(bool(cond))
    print(("  ok   " if cond else "  FAIL ") + name + ("" if cond else "  -- %r" % (detail,)))


SCRIPTS = {"good.py": "print('SECRETLESS OK'); print('2/2 passed')",
           "bad.py": "print('first line'); print('FAIL the number is wrong'); print('1/2 passed'); raise SystemExit(1)",
           "slow.py": "import time; print('started', flush=True); time.sleep(30)"}


def run(tmp, env):
    for n, text in SCRIPTS.items():
        with open(os.path.join(tmp, n), "w", encoding="utf-8") as fh:
            fh.write(text)
    keep = {k: v for k, v in os.environ.items() if k not in ("COVENANT_SUITE_OUTCOMES", "GITHUB_ACTIONS")}
    with patch.dict(os.environ, dict(keep, **env), clear=True), \
            patch.multiple(ONE, HERE=tmp, stage=lambda say: tmp, INFORMATIONAL={},
                           SUITES=[("good.py", 20, "B"), ("bad.py", 20, "B"), ("slow.py", 2, "B")]), \
            contextlib.redirect_stdout(io.StringIO()):
        return [(r[0], r[1]) for r in ONE.phase_sweep(lambda *a: None)]


def rows(path):
    with open(path, encoding="utf-8") as fh:
        return [json.loads(x) for x in fh]


with tempfile.TemporaryDirectory(prefix="so1_") as tmp:
    kept = os.path.join(tmp, "logs", "suite_outcomes.jsonl")
    first = run(tmp, {})
    got = {r["suite"]: r for r in rows(kept)}
    check("SO1a one line for each suite, with the state the run gave it", {k: v["state"] for k, v in got.items()} == dict(first), (first, got))
    check("SO1a the failed suite's own words are kept", "FAIL the number is wrong" in got["bad.py"].get("tail", "") and got["bad.py"]["reasons"], got["bad.py"])
    check("SO1a the one that ran out of time says so, with what it had printed",
          "timeout" in got["slow.py"]["reasons"] and "started" in got["slow.py"].get("tail", ""), got["slow.py"])
    check("SO1a of a clean suite no output is kept", "tail" not in got["good.py"], got["good.py"])
    g = got["slow.py"]
    check("SO1a each line has the time limit, the memory free then, and the kind of run",
          g["limit_s"] == 2 and g["kind"] == "full" and isinstance(g["free_mb"], int) and 50 < g["free_mb"] < 4_000_000, g)
    check("SO1a outside a git folder the code it ran on is said to be unknown", g["head"] is None and g["changed_py"] is None, g)
    run(tmp, {})
    both = [r for r in rows(kept) if r["suite"] == "bad.py"]
    check("SO1b the next run adds and does not write over", len(both) == 2 and all("number is wrong" in r["tail"] for r in both), both)
    size = os.path.getsize(kept)
    off, online = run(tmp, {"COVENANT_SUITE_OUTCOMES": "off"}), run(tmp, {"GITHUB_ACTIONS": "true"})
    check("SO1c switched off, and on the online runner, nothing is written and the run is the same",
          os.path.getsize(kept) == size and off == first == online, (size, off, online))
    blocked = run(tmp, {"COVENANT_SUITE_OUTCOMES": tmp})                 # a folder: it cannot be opened as a file
    check("SO1c a line that cannot be written changes nothing about the run", blocked == first, blocked)

check("SO1e the repair's re-run, a run of named suites and a full sweep are told apart",
      [ONE.run_facts(o, p)["kind"] for o, p in ((["a.py"], "ops/sweep_heal_last.txt"), (["a.py"], "x.txt"), (None, "x.txt"))]
      == ["rerun", "named", "full"])
with tempfile.TemporaryDirectory(prefix="so1_git_") as tmp:
    def git(*a):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t.invalid", "-c", "core.hooksPath=none"] + list(a),
                              cwd=tmp, capture_output=True, text=True, encoding="utf-8")
    git("init", "-q")
    with open(os.path.join(tmp, "a.py"), "w", encoding="utf-8") as fh:
        fh.write("x = 1\n")
    git("add", "a.py")
    git("commit", "-q", "-m", "one")
    with patch.object(ONE, "HERE", tmp):
        clean = ONE.run_facts(None, None)
        with open(os.path.join(tmp, "a.py"), "w", encoding="utf-8") as fh:
            fh.write("x = 2\n")
        dirty = ONE.run_facts(None, None)
    check("SO1e the commit is named, and code changed since it is counted",
          len(clean["head"] or "") == 40 == len(dirty["head"] or "") and (clean["changed_py"], dirty["changed_py"]) == (0, 1), (clean, dirty))

row = ONE._SuiteResult(("x.py", "FAIL", 1.0, 0, 1), True)
with tempfile.TemporaryDirectory(prefix="so1_") as tmp:
    p = os.path.join(tmp, "o.jsonl")
    with patch.dict(os.environ, {}, clear=False):
        os.environ.pop("GITHUB_ACTIONS", None)
        ONE.keep_outcome(row, "\n".join("line %d " % i + "y" * 500 for i in range(500)), ["1 check(s) failed"], {"run": "t"}, path=p)
    tail = rows(p)[0]["tail"]
    check("SO1d a long output is cut to its end, at most 3000 characters", len(tail) <= 3000 and "line 499" in tail, len(tail))

print("SO1: %d/%d passed" % (sum(R), len(R)))
sys.exit(0 if R and all(R) else 1)
