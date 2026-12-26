#!/usr/bin/env python3
"""WL1 (A596): one tree, one watchdog, by a lock the OS holds; and a lock that fails wrongly never means no watchdog.

REAL PROCESSES, NO REAL WATCHDOG. Each case copies covenant_watchdog.py and the modules its start needs into a temp
folder and runs main() there from a small driver that replaces the two parts that look outside: one_pass() (it asks
the nodes) becomes a line in a file, _evict_twins() (it lists and stops processes) becomes nothing. The lock, the pid
file, the log and the loop are the shipped code. No node is asked, no process but this suite's own is stopped.

    python test_wl1_watchdog_lock.py
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = tempfile.mkdtemp(prefix="wl1_")
FILES = ("covenant_watchdog.py", "covenant_oslock.py", "covenant_quiet.py", "covenant_watchdog_guard.py")
RESULTS, STARTED = [], []

DRIVER = r"""
import os, sys
tree, wait = sys.argv[1], float(sys.argv[2])
sys.path.insert(0, tree)
import covenant_watchdog as W
assert os.path.dirname(os.path.abspath(W.__file__)) == os.path.abspath(tree), W.__file__
W.one_pass = lambda *a, **k: open(os.path.join(tree, "rounds.txt"), "a").write("%d\n" % os.getpid())
W._evict_twins = lambda: None
W.WD_LOCK_WAIT_S = wait
if len(sys.argv) > 3 and sys.argv[3] == "no-lock-check":
    W.claim_single = lambda wait_s=None: ("held", "")
print("PID %d" % os.getpid(), flush=True)
sys.argv = ["covenant_watchdog.py", "--interval", "1"]
W.main()
"""

HOLDER = r"""
import json, os, sys, time
sys.path.insert(0, sys.argv[1])
import covenant_oslock as L
fh = L.acquire(os.path.join(sys.argv[1], "logs", "watchdog.lock"))
assert fh is not None
fh.seek(0); fh.truncate(); fh.write(sys.argv[2].replace("ME", str(os.getpid())).encode()); fh.flush()
print("PID %d" % os.getpid(), flush=True)
time.sleep(120)
"""


def check(label, ok, detail=""):
    RESULTS.append(bool(ok))
    print("%s  %s%s" % ("ok  " if ok else "FAIL", label, "" if ok else "  " + str(detail)[-400:]), flush=True)


class Proc:
    """One child. `pid` is the interpreter's own (under a Windows venv the launcher's pid is a different one)."""

    def __init__(self, code, *args, wait_pid=True):
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        self.out = tempfile.NamedTemporaryFile("w", dir=ROOT, prefix="out_", suffix=".txt", delete=False)
        self.p = subprocess.Popen([sys.executable, "-c", code] + [str(a) for a in args], cwd=ROOT, env=env,
                                  stdout=self.out, stderr=subprocess.STDOUT)
        STARTED.append(self)
        self.pid = None
        if wait_pid:
            self.ready()

    def ready(self, budget=60):
        until(lambda: "PID " in self.text() or self.p.poll() is not None, budget)
        t = self.text()
        self.pid = int(t.split("PID ", 1)[1].split()[0]) if "PID " in t else None
        return self

    def text(self):
        with open(self.out.name, encoding="utf-8", errors="replace") as fh:
            return fh.read()

    def kill(self):
        if self.p.poll() is None and self.pid:
            try:
                os.kill(self.pid, signal.SIGTERM if os.name == "nt" else signal.SIGKILL)
            except OSError:
                pass
        try:
            self.p.wait(20)
        except subprocess.TimeoutExpired:
            self.p.kill()

    def left(self, budget=40):
        try:
            return self.p.wait(budget)
        except subprocess.TimeoutExpired:
            return None


def until(fn, budget=30):
    end = time.time() + budget
    while time.time() < end:
        if fn():
            return True
        time.sleep(0.1)
    return bool(fn())


def tree(name, without=()):
    d = os.path.join(ROOT, name)
    os.makedirs(os.path.join(d, "logs"))
    for f in FILES:
        if f not in without:
            shutil.copy2(os.path.join(HERE, f), d)
    return d


def read(d, *parts):
    try:
        with open(os.path.join(d, *parts), encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def rounds(d, proc):
    return read(d, "rounds.txt").split().count(str(proc.pid))


def works(d, proc, more=2, budget=40):
    """The process completes `more` further rounds."""
    n = rounds(d, proc)
    return until(lambda: rounds(d, proc) >= n + more, budget)


def note(pid, t=None):
    return json.dumps({"pid": pid, "t": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(t))})


def main():
    # ---- a second one leaves, and touches nothing the guard reads
    d = tree("second")
    a = Proc(DRIVER, d, 1)
    check("W1 the first watchdog runs and holds the lock", works(d, a) and json.loads(read(d, "logs", "watchdog.lock"))["pid"] == a.pid)
    b = Proc(DRIVER, d, 1)
    rc = b.left()
    check("W2 a second one leaves by itself, exit 0", rc == 0 and "already at work" in b.text(), (rc, b.text()))
    check("W3 the first is still working", works(d, a) and rounds(d, b) == 0, read(d, "rounds.txt")[-200:])
    check("W4 the pid file still names the first, and the log says one start",
          read(d, "logs", "watchdog.pid").strip() == str(a.pid) and read(d, "logs", "watchdog.log").count("watchdog started") == 1,
          read(d, "logs", "watchdog.log"))
    # ---- a restart right after a kill
    ok = 0
    for _ in range(5):
        a.kill()
        a = Proc(DRIVER, d, 20)
        ok += works(d, a, 1)
    check("W5 five times: killed, and a new one started at once takes over", ok == 5, "%d of 5" % ok)
    # ---- started while the old one is still going, which is then stopped
    c = Proc(DRIVER, d, 20)
    time.sleep(1.5)
    a.kill()
    check("W6 one that was already waiting takes over when the holder is killed", works(d, c), c.text())
    c.kill()

    # ---- the same moment
    kept = []
    for i in range(3):
        d = tree("race%d" % i)
        pair = [Proc(DRIVER, d, 1, wait_pid=False), Proc(DRIVER, d, 1, wait_pid=False)]
        [p.ready() for p in pair]
        until(lambda: any(p.p.poll() is not None for p in pair), 40)
        time.sleep(1)
        kept.append(sum(p.p.poll() is None for p in pair))
        [p.kill() for p in pair]
    check("W7 two started together, three times: exactly one stays each time", kept == [1, 1, 1], kept)

    # ---- the lock fails wrongly: there is still a watchdog
    d = tree("nofile")
    os.makedirs(os.path.join(d, "logs", "watchdog.lock"))          # a folder where the lock file should be
    p = Proc(DRIVER, d, 1)
    check("W8 the lock file cannot be opened: it runs, and says it has no lock",
          works(d, p) and "running WITHOUT the single-watchdog lock" in read(d, "logs", "watchdog.log"), p.text())
    p.kill()
    d = tree("nomodule", without=("covenant_oslock.py",))
    p = Proc(DRIVER, d, 1)
    check("W9 the lock module is missing: it runs, and says so",
          works(d, p) and "running WITHOUT" in read(d, "logs", "watchdog.log"), p.text())
    p.kill()
    gone = subprocess.Popen([sys.executable, "-c", "pass"])
    gone.wait()
    for label, text in (("W10 held by something that names a dead process", note(gone.pid)),
                        ("W11 held by something that left no note", ""),
                        ("W12 held by a watchdog that has written nothing for 2 hours", note("PLACE", time.time() - 7200).replace('"PLACE"', "ME"))):
        d = tree(label.split()[0])
        h = Proc(HOLDER, d, text)
        p = Proc(DRIVER, d, 1)
        check(label + ": the newcomer runs", h.p.poll() is None and works(d, p) and "running WITHOUT" in read(d, "logs", "watchdog.log"),
              h.text() + p.text())
        if label.startswith("W12"):
            h.kill()
            check("W13 once that lock is free, the one running without it takes it",
                  until(lambda: "this process holds it now" in read(d, "logs", "watchdog.log")) and works(d, p), read(d, "logs", "watchdog.log"))
            q = Proc(DRIVER, d, 1)
            check("W14 ...and from then on a second one leaves", q.left() == 0 and works(d, p), q.text())
        p.kill()
        h.kill()

    # ---- slow is not hung. W12 said 40 minutes until 2026-12-25, when a watchdog at work was silent for 2,256 s
    d = tree("slow")
    h = Proc(HOLDER, d, note("PLACE", time.time() - 2400).replace('"PLACE"', "ME"))
    p = Proc(DRIVER, d, 1)
    check("W18 held by a watchdog that wrote 40 minutes ago, in a long round: the newcomer leaves",
          h.pid is not None and p.left() == 0 and "already at work" in p.text(), p.text())
    p.kill()
    h.kill()

    # ---- running without the lock beside a working holder: the one without it leaves
    d = tree("stepdown")
    h = Proc(HOLDER, d, "")
    p = Proc(DRIVER, d, 1)
    ran = works(d, p, 1)
    h.kill()                                                       # and at once a holder that works
    h = Proc(HOLDER, d, note("PLACE").replace('"PLACE"', "ME"), wait_pid=False).ready()
    if h.pid is None:                                              # the watchdog won the free lock first: also one watchdog
        check("W15 beside a working holder, one of the two leaves", ran and works(d, p), p.text())
    else:
        check("W15 beside a working holder, one of the two leaves", ran and p.left() == 0 and "this one leaves" in read(d, "logs", "watchdog.log"), p.text())
    h.kill()
    p.kill()

    # ---- --once is a reading, not a watchdog: the lock never refuses it
    d = tree("once")
    a = Proc(DRIVER, d, 1)
    works(d, a, 1)
    once = DRIVER.replace('["covenant_watchdog.py", "--interval", "1"]', '["covenant_watchdog.py", "--once"]').replace(
        '"%d\\n" % os.getpid())', '"%d\\n" % os.getpid()) and None')
    o = Proc(once, d, 1)
    check("W16 --once runs beside a working watchdog", o.left() == 0 and rounds(d, o) == 1 and works(d, a), o.text())
    a.kill()

    # ---- the other way: without the check, two run. Otherwise W2 and W7 prove nothing.
    d = tree("broken")
    a, b = Proc(DRIVER, d, 1, "no-lock-check"), Proc(DRIVER, d, 1, "no-lock-check")
    check("W17 with the lock check taken out, two watchdogs run at once", works(d, a) and works(d, b) and works(d, a), read(d, "rounds.txt")[-200:])
    print("WL1: %d/%d passed" % (sum(RESULTS), len(RESULTS)))
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    try:
        rc = main()
    finally:
        for proc in STARTED:
            proc.kill()
    raise SystemExit(rc)
