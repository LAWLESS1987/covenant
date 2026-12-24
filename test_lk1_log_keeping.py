#!/usr/bin/env python3
"""LK1 (A594): a log that rotates loses no line, and the two logs that never rotated now do.

Everything runs in a temp folder: the shipped covenant_logkeep, the watchdog's own log(), its self-evaluation ledger
and the guard's glog(), each pointed there. Every line written carries a number, and after the rotations every number
is looked for, once, across the log, its slots and the archive.

    python test_lk1_log_keeping.py
"""
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_logkeep as K            # noqa: E402
import covenant_oslock as L             # noqa: E402
import covenant_watchdog as W           # noqa: E402
import covenant_watchdog_guard as G     # noqa: E402
import guard_freshness as F             # noqa: E402

ROOT = tempfile.mkdtemp(prefix="lk1_")
RESULTS = []


def check(label, ok, detail=""):
    RESULTS.append(bool(ok))
    print("%s  %s%s" % ("ok  " if ok else "FAIL", label, "" if ok else "  " + str(detail)[-300:]), flush=True)


def folder(name):
    d = os.path.join(ROOT, name)
    os.makedirs(d)
    return d


def numbers(d):
    """Every line number found anywhere under d, with how often."""
    got = Counter()
    for base, _dirs, names in os.walk(d):
        for n in names:
            with open(os.path.join(base, n), encoding="utf-8", errors="replace") as fh:
                got.update(int(x) for x in re.findall(r"line-(\d+)\b", fh.read()))
    return got


def every(d, n):
    got = numbers(d)
    return got == Counter(range(n)), "%d of %d present, %d twice" % (len(got), n, sum(v > 1 for v in got.values()))


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def main():
    # ---- the watchdog's own log: far more than the five slots hold
    d = folder("wd")
    real = W.LOGDIR, W.LOGFILE, W.LOG_MAX_BYTES
    W.LOGDIR, W.LOGFILE, W.LOG_MAX_BYTES = d, os.path.join(d, "watchdog.log"), 400
    out, sys.stdout = sys.stdout, open(os.devnull, "w")
    try:
        for i in range(120):
            W.log("INFO", "line-%d" % i)
    finally:
        sys.stdout.close()
        sys.stdout = out
        W.LOGDIR, W.LOGFILE, W.LOG_MAX_BYTES = real
    slots = sorted(n for n in os.listdir(d) if re.fullmatch(r"watchdog\.log(\.\d+)?", n))
    kept = os.listdir(os.path.join(d, "archive")) if os.path.isdir(os.path.join(d, "archive")) else []
    ok, why = every(d, 120)
    check("K1 120 lines through the watchdog's log(): every one is still there, once", ok, why)
    check("K2 five slots stay beside the log and the older ones are in the archive, each under its date",
          slots == ["watchdog.log"] + ["watchdog.log.%d" % i for i in range(1, 6)] and kept
          and all(re.fullmatch(r"watchdog\.log\.\d{8}T\d{6}Z(-\d+)?", n) for n in kept), (slots, kept))

    # ---- the way it was: the fifth slot is overwritten
    d = folder("old")
    p = os.path.join(d, "watchdog.log")

    def old_rotate():
        if os.path.exists(p) and os.path.getsize(p) > 400:
            for i in range(4, 0, -1):
                if os.path.exists("%s.%d" % (p, i)):
                    os.replace("%s.%d" % (p, i), "%s.%d" % (p, i + 1))
            os.replace(p, p + ".1")
    for i in range(120):
        old_rotate()
        put(p, "2026-12-24T00:00:00Z INFO  line-%d\n" % i)
    check("K3 the rotation this replaces, on the same 120 lines, loses some (so K1 can fail)", not every(d, 120)[0])

    # ---- a step that cannot be taken stops the rotation and loses nothing
    d = folder("stuck")
    p = os.path.join(d, "a.log")
    for i in range(1, 6):
        put("%s.%d" % (p, i), "line-%d\n" % i)
    put(p, "line-0\n" * 1 + "x" * 500 + "\n")
    put(os.path.join(d, "archive"), "")                             # a FILE where the archive folder should be
    check("K4 the archive cannot be made: nothing moves, nothing is lost",
          K.rotate(p, 100) is False and every(d, 6)[0] and os.path.getsize(p) > 500, sorted(os.listdir(d)))
    os.rename(os.path.join(d, "archive"), os.path.join(d, "was-in-the-way"))
    held = L.acquire(os.path.join(d, "rotate.lock"))
    check("K5 another process is rotating this folder: this one does nothing", K.rotate(p, 100) is False and every(d, 6)[0])
    L.release(held)
    check("K6 ...and once it is free the same call rotates, with everything kept",
          K.rotate(p, 100) is True and every(d, 6)[0] and not os.path.exists(p), sorted(os.listdir(d)))
    if os.name == "nt":
        put(p, "line-6\n" + "x" * 500 + "\n")
        with open(p, "a", encoding="utf-8") as writer:              # as a running sweep holds logs/sweep_remedy.log
            stuck = K.rotate(p, 100)
            writer.write("line-7\n")
        check("K7 a log another program holds open is left where it is, and its next line is not lost",
              stuck is False and every(d, 8)[0], every(d, 8)[1])
        check("K8 ...and it rotates once that program is done", K.rotate(p, 100) is True and every(d, 8)[0], every(d, 8)[1])
    same = folder("same")
    for i in range(3):
        q = os.path.join(same, "b.log.5")
        put(q, "line-%d\n" % i)
        os.utime(q, (1000000000, 1000000000))
        K.archive(q)
    check("K9 three files with the same last-write time are three files in the archive", every(same, 3)[0]
          and len(os.listdir(os.path.join(same, "archive"))) == 3, os.listdir(os.path.join(same, "archive")))

    # ---- two processes rotating and writing the same log at the same time. The writes take turns, the rotations do not:
    # on Windows two programs appending at once overwrite each other's lines with no rotation anywhere (measured
    # 2026-12-24: 46 to 55 of 400 gone), and this check is about the rotation.
    d = folder("two")
    p = os.path.join(d, "c.log")
    code = ("import sys, time; sys.path.insert(0, sys.argv[1]); import covenant_logkeep as K, covenant_oslock as L\n"
            "p, a = sys.argv[2], int(sys.argv[3])\n"
            "for i in range(a, a + 400, 2):\n"
            "    K.rotate(p, 300)\n"
            "    turn = L.acquire(p + '.turn')\n"
            "    while turn is None: time.sleep(0.001); turn = L.acquire(p + '.turn')\n"
            "    for _ in range(2000):\n"
            "        try:\n"
            "            fh = open(p, 'a', encoding='utf-8', newline='\\n'); break\n"
            "        except OSError: time.sleep(0.005)\n"
            "    fh.write('line-%d\\n' % i); fh.close(); L.release(turn)\n")
    ps = [subprocess.Popen([sys.executable, "-c", code, HERE, p, str(a)]) for a in (0, 1)]
    rcs = [x.wait(120) for x in ps]
    check("K10 two processes writing and rotating one log: every line of both is there, once", rcs == [0, 0] and every(d, 400)[0], every(d, 400)[1])

    # ---- the self-evaluation ledger's second copy
    d = folder("eval")
    real = W.SELF_EVAL_PATH, W.SELF_EVAL_MAX_BYTES
    W.SELF_EVAL_PATH, W.SELF_EVAL_MAX_BYTES = os.path.join(d, "SELF_EVAL.md"), 600
    try:
        wrote = [W._self_eval_write("## block\nline-%d %s\n" % (i, "x" * 150)) for i in range(20)]
    finally:
        W.SELF_EVAL_PATH, W.SELF_EVAL_MAX_BYTES = real
    check("K11 the self-evaluation ledger rotates several times and keeps every block",
          all(wrote) and every(d, 20)[0] and len(os.listdir(os.path.join(d, "self_eval_archive"))) >= 2, every(d, 20)[1])

    # ---- the two logs that never rotated
    d = folder("two_logs")
    real = W.LOGDIR, W.KEPT_LOG_MAX_BYTES, W._self_eval["persist"]
    W.LOGDIR, W.KEPT_LOG_MAX_BYTES = d, 1000
    sweep = os.path.join(d, "sweep_remedy.log")
    try:
        put(sweep, "line-0\n" + "x" * 2000 + "\n")
        W._self_eval["persist"] = False
        W._keep_logs()
        check("K12 outside the daemon (a test, --once) nothing is moved", os.path.getsize(sweep) > 2000)
        W._self_eval["persist"] = True
        W._keep_logs()
        check("K13 the daemon moves an over-full sweep_remedy.log on", not os.path.exists(sweep) and os.path.exists(sweep + ".1") and every(d, 1)[0], os.listdir(d))
    finally:
        W.LOGDIR, W.KEPT_LOG_MAX_BYTES, W._self_eval["persist"] = real
    real = G.LOGDIR, G.GUARD_LOG, G.GUARD_LOG_MAX_BYTES
    d = folder("guard")
    G.LOGDIR, G.GUARD_LOG, G.GUARD_LOG_MAX_BYTES = d, os.path.join(d, "guard.log"), 500
    out, sys.stdout = sys.stdout, open(os.devnull, "w")
    try:
        for i in range(60):
            G.glog("line-%d" % i)
    finally:
        sys.stdout.close()
        sys.stdout = out
        G.LOGDIR, G.GUARD_LOG, G.GUARD_LOG_MAX_BYTES = real
    ok, why = every(d, 60)
    check("K14 guard.log rotates and keeps every line", ok and os.path.exists(os.path.join(d, "guard.log.1")), why)

    # ---- the reader of guard.log still has its history on the pass after a rotation
    d = folder("fresh")
    p = os.path.join(d, "guard.log")
    put(p + ".1", "2026-12-24T00:00:00Z ok\n2026-12-24T00:02:00Z ok\n")
    put(p, "2026-12-24T00:04:00Z ok\n")
    check("K15 guard_freshness reads the slot before the live log too", len(F.stamps(p)) == 3, F.stamps(p))
    print("LK1: %d/%d passed" % (sum(RESULTS), len(RESULTS)))
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
