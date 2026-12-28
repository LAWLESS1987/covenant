#!/usr/bin/env python3
"""A639 -- the self-check's "git" line warns for a reason, and can be green (2026-12-27).

It said WARN in 223 of 223 readings. RUNS the real covenant_watchdog._git_reading on a throwaway repository: no network, no live file."""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("COVENANT_WATCHDOG_LOG", os.path.join(tempfile.mkdtemp(prefix="a639_"), "w.log"))
import covenant_watchdog as WD   # noqa: E402

results = []


def check(name, ok, seen=""):
    results.append(bool(ok))
    print("%s  %s%s" % ("ok  " if ok else "FAIL", name, "" if ok else "   <- " + str(seen)[:300]))


def git(*a):
    subprocess.run(("git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.hooksPath=/dev/null") + a,
                   cwd=WD.HERE, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def write(name, text):
    p = os.path.join(WD.HERE, *name.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def save(name, text):
    write(name, text)
    git("add", "-A", "--", name)
    git("commit", "-q", "-m", name)


WD.HERE = tempfile.mkdtemp(prefix="a639_repo_")
git("init", "-q")
save("run.py", "a = 1\n")
save("ops/ledger.jsonl", "{}\n")
check("A639.1 no origin/main to compare with: WARN, never PASS", (WD._git_reading() or [""])[0] == "WARN", WD._git_reading())
git("update-ref", "refs/remotes/origin/main", "HEAD")
v = WD._git_reading()
check("A639.2 the same as main: PASS", v[0] == "PASS", v)
save("ops/ledger.jsonl", "{}\n{}\n")
write("ops/ledger.jsonl", "{}\n{}\n{}\n")
write("ops/new_note.md", "x\n")
save(".trash/old.py", "retired\n")
save("gone.py.retired", "retired\n")
v = WD._git_reading()
check("A639.3 the everyday state -- records ahead of main, records being written, retired copies -- is PASS and still says the counts",
      v[0] == "PASS" and "3 ahead / 0 behind" in v[1] and "2 file(s) not committed" in v[1], v)
save("only here.py", "b = 2\n")
v = WD._git_reading()
check("A639.4 a program that main does not have: WARN, and it is named", v[0] == "WARN" and "1 program(s) here differ from main: only here.py" in v[1], v)
git("update-ref", "refs/remotes/origin/main", "HEAD")
write("run.py", "a = 2\n")
v = WD._git_reading()
check("A639.5 a program changed by hand and not committed: WARN, and it is named", v[0] == "WARN" and "1 program(s) changed and not committed: run.py" in v[1], v)
git("add", "run.py")
v = WD._git_reading()
check("A639.6 ... also when it is staged", v[0] == "WARN" and "run.py" in v[1], v)
git("commit", "-q", "-m", "run")
git("update-ref", "refs/remotes/origin/main", "HEAD")
git("reset", "-q", "--hard", "HEAD~1")
v = WD._git_reading()
check("A639.7 main has something that is not live here: WARN", v[0] == "WARN" and "1 commit(s) of main are not live here" in v[1], v)
git("reset", "-q", "--hard", "refs/remotes/origin/main")
real = WD._git
WD._git = lambda *a, **k: None if a[0] == "diff" else real(*a, **k)
v = WD._git_reading()
check("A639.8 git cannot compare: WARN, never PASS", v[0] == "WARN" and "could not be read" in v[1], v)
WD._git = real
write("holdings.csv", "x\n")
v = WD._git_reading()
check("A639.9 what looks like a portfolio file is still FAIL", v[0] == "FAIL", v)
print("A639: %d/%d passed" % (sum(results), len(results)))
sys.exit(0 if all(results) else 1)
