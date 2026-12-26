#!/usr/bin/env python3
"""test_du1_durable.py -- DU1: the machine survives the power going out.

HIS REQUIREMENT, 2026-09-19: "Must survive power loss."

WHAT IS PINNED HERE, and why each one rather than a general claim:

  DU1.a-f  durable.write_text / write_json / append_line / rewrite_lines. The
           property that matters is driven, not asserted: at the instant
           before the rename, the TARGET still holds the OLD bytes. That is
           what `open(path,"w")` cannot do, because it truncates first.
  DU2.a-c  THE CALL SITES, which is where the last version of this lesson was
           lost. ai_memory_system had a correct atomic write since before any
           of this and it stayed private to that subsystem, so three live
           ledgers went on truncating. A helper nobody calls is not a fix, so
           these drive the REAL functions -- note_request's trim, the trader's
           save_state, signal_watch's save_state -- and assert each one goes
           through os.replace.
  DU3.a-b  THE CHAIN, measured rather than assumed: every node database must
           be SQLite in WAL mode with synchronous=FULL. That is what makes a
           committed block survive the cut, and it is the reason none of the
           work above touches the chain. Pinned so a later change cannot
           quietly drop it to NORMAL and leave this suite still green.

WHAT THIS CANNOT PROMISE, and the suite says so rather than implying
otherwise: a drive that lies about fsync cannot be made honest from here.
What is checked is that THIS process issues the flush and renames atomically.

    python test_du1_durable.py
"""
from __future__ import annotations

import errno
import glob
import json
import os
import pathlib
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import durable                                                   # noqa: E402

results, UNRUN = [], []


def check(label, ok, detail=""):
    results.append((label, bool(ok)))
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}" + (f"  -- {detail}" if detail else ""))


def not_run(label, why):
    """A section that CANNOT be measured here is neither a pass nor a failure.

    DU3 reads the node databases, which are gitignored and which covenant_one's
    staged copy does not contain -- so the first sweep after this suite landed
    reported it FAIL 9/10 on a machine where nothing was wrong. A check that is
    red by construction in the place a person actually reads it is A60, which
    is the defect I spent today removing from three other files; manufacturing
    a fourth would be worse than the gap it was covering. Marking it NOT RUN
    keeps the sweep honest AND keeps the measurement real where it can be
    taken: run this suite in the working tree, beside the databases."""
    UNRUN.append((label, why))
    print(f"  [NOT RUN] {label}  -- {why}")


class ReplaceSpy:
    """Records what the TARGET held at the moment os.replace was called.

    This is the whole power-loss property in one observation: if the target
    still has the old content right up to the rename, then no reader and no
    power cut can ever see a half-written file."""

    def __init__(self):
        self.during = []
        self.calls = 0
        self._real = os.replace

    def __enter__(self):
        def spy(src, dst):
            self.calls += 1
            try:
                with open(dst, encoding="utf-8") as fh:
                    self.during.append(fh.read())
            except OSError:
                self.during.append(None)          # did not exist yet
            return self._real(src, dst)
        os.replace = spy
        return self

    def __exit__(self, *a):
        os.replace = self._real
        return False


def helper_checks():
    d = tempfile.mkdtemp(prefix="du1_")
    try:
        p = os.path.join(d, "x.json")
        durable.write_json(p, {"a": 1})
        durable.write_json(p, {"a": 2})
        check("DU1.a write_json replaces the file with the new content",
              json.load(open(p, encoding="utf-8")) == {"a": 2})

        with ReplaceSpy() as spy:
            durable.write_json(p, {"a": 3})
        check("DU1.b THE PROPERTY: the target still holds the OLD content at "
              "the instant of the rename -- no reader can see a torn file",
              spy.calls == 1 and json.loads(spy.during[0]) == {"a": 2},
              str(spy.during)[:60])

        before = open(p, encoding="utf-8").read()
        try:
            durable.write_json(p, {"bad": {1, 2}})
            raised = False
        except TypeError:
            raised = True
        check("DU1.c an object that will not serialise raises and leaves the "
              "old file intact -- it is not destroyed and then failed on",
              raised and open(p, encoding="utf-8").read() == before)

        class Boom:
            def __str__(self):
                raise RuntimeError("disk on fire")

        before = open(p, encoding="utf-8").read()
        try:
            durable.write_text(p, Boom())
            raised = False
        except Exception:                                        # noqa: BLE001
            raised = True
        check("DU1.d a failure MID-WRITE leaves the old file intact",
              raised and open(p, encoding="utf-8").read() == before)
        check("DU1.e ...and leaves no .tmp-*.part litter for the next scan to "
              "find and try to read",
              glob.glob(os.path.join(d, ".tmp-*.part")) == [])

        lp = os.path.join(d, "l.jsonl")
        durable.append_line(lp, '{"n":1}')
        durable.append_line(lp, '{"n":2}\n')
        with ReplaceSpy() as spy:
            durable.rewrite_lines(lp, ['{"n":2}\n'])
        check("DU1.f a ledger TRIM goes through the rename too -- the "
              "operation that could lose the whole file, not one row",
              spy.calls == 1 and open(lp, encoding="utf-8").read() == '{"n":2}\n')

        # DU1.g (laptop audit, 2026-12-24): with open(path, "a") three programs on Windows lost 805 of 6,000 rows.
        rp = os.path.join(d, "missing folder", "race.jsonl")
        child = ("import sys, time; sys.path.insert(0, sys.argv[1]); import durable\n"
                 "while time.time() < float(sys.argv[4]): pass\n"
                 "for i in range(1000): durable.append_line(sys.argv[2], sys.argv[3] * (300 + 37 * int(sys.argv[3])), fsync=False)\n")
        ps = [subprocess.Popen([sys.executable, "-c", child, HERE, rp, str(w), str(time.time() + 2)]) for w in (1, 2, 3)]
        codes = [q.wait(90) for q in ps]
        with open(rp, encoding="utf-8") as fh:
            rows = fh.read().split("\n")
        whole = sum(r == r[0] * (300 + 37 * int(r[0])) for r in rows if r)
        check("DU1.g three programs that append at the same moment lose no row "
              "and spoil none", codes == [0, 0, 0] and whole == 3000 and len(rows) == 3001,
              "%s: %d whole of 3000, %d lines" % (codes, whole, len(rows) - 1))
        # DU1.h (the check of it, 2026-12-25): on a full disk Linux takes what fits and says so only in the count.
        real_write, cut = os.write, None
        os.write = lambda fd, b: real_write(fd, b[:20])
        try:
            durable.append_line(rp, "z" * 200, fsync=False)
        except OSError as e:
            cut = e.errno
        finally:
            os.write = real_write
        check("DU1.h a row of which only a part went in is an error, never a row that counts as written", cut == errno.ENOSPC, str(cut))
        there = pathlib.Path(d) / "by_path.jsonl"
        durable.append_line(there, "{}", fsync=False)
        check("DU1.i ...and the path may be a path object, as it could before", there.read_text(encoding="utf-8") == "{}\n")
        flushed, real_fsync = [], os.fsync
        os.fsync = lambda fd: (flushed.append(fd), real_fsync(fd))[1]
        try:
            durable.append_line(there, "{}")
            durable.append_line(there, "{}", fsync=False)
        finally:
            os.fsync = real_fsync
        check("DU1.j a row is flushed to the platter, unless the caller says that it need not be", len(flushed) == 1, str(flushed))
    finally:
        shutil.rmtree(d, ignore_errors=True)


def verdict_checks():
    """Every program that asks the gate writes its verdict to the same two files, so that append is a call site as well."""
    import covenant_judge_defer as JD

    d, real, calls = tempfile.mkdtemp(prefix="du2v_"), durable.append_line, []
    vp, said = os.path.join(d, "new", "v.jsonl"), types.SimpleNamespace(violates=False, reasoning="r")
    try:
        durable.append_line = lambda *a, **k: (calls.append(a[0]), real(*a, **k))[1]
        first = JD.record_verdict({"message": "a gift of 5"}, said, "stub", "test", vp)
        durable.append_line = real
        check("DU2.d a verdict is written with the append that several programs may do at once", first and calls == [vp], str(calls)[:80])
        sys.modules["durable"] = None                                      # as on the phone, whose build carries no durable.py
        second = JD.record_verdict({"message": "a gift of 6"}, said, "stub", "test", vp)
        with open(vp, encoding="utf-8") as fh:
            check("DU2.e and where durable.py is not carried it is written all the same", second and len(fh.readlines()) == 2)
    finally:
        durable.append_line, sys.modules["durable"] = real, durable
        shutil.rmtree(d, ignore_errors=True)


def call_site_checks():
    """A helper nobody calls is not a fix. These drive the REAL functions."""
    import covenant_app_update as AU

    d = tempfile.mkdtemp(prefix="du2_")
    saved = (AU.DIR, AU.REQUESTS, AU.REQUESTS_KEEP)
    try:
        AU.DIR = d
        AU.REQUESTS = os.path.join(d, "requests.jsonl")
        AU.REQUESTS_KEEP = 5
        for i in range(5):
            AU.note_request("/app/latest", "phone", "b%d" % i, "served")
        with ReplaceSpy() as spy:
            AU.note_request("/app/latest", "phone", "trim", "served")
        rows = AU.requests_tail(0)
        check("DU2.a note_request's TRIM renames instead of truncating -- the "
              "update door's whole audit trail was in that window",
              spy.calls >= 1 and len(rows) == 5 and rows[-1]["offered"] == "trim",
              "replaces=%d rows=%d" % (spy.calls, len(rows)))
    finally:
        AU.DIR, AU.REQUESTS, AU.REQUESTS_KEEP = saved
        shutil.rmtree(d, ignore_errors=True)

    import covenant_trader as T
    d = tempfile.mkdtemp(prefix="du2t_")
    real = T.STATE
    try:
        T.STATE = os.path.join(d, "state.json")
        T.save_state({"orders_today": [1, 2], "sealed_signals": 7})
        with ReplaceSpy() as spy:
            T.save_state({"orders_today": [1, 2, 3], "sealed_signals": 8})
        check("DU2.b the trader's save_state renames -- orders_today and "
              "sealed_signals are what the daily caps are computed FROM, and "
              "load_state returns DEFAULTS on a parse failure, so a truncated "
              "state silently resets today's order count",
              spy.calls == 1 and json.loads(spy.during[0])["sealed_signals"] == 7,
              "replaces=%d" % spy.calls)
    finally:
        T.STATE = real
        shutil.rmtree(d, ignore_errors=True)

    import signal_watch as SW
    d = tempfile.mkdtemp(prefix="du2s_")
    real = SW.STATE
    try:
        SW.STATE = os.path.join(d, "sig.json")
        SW.save_state({"open": 3})
        with ReplaceSpy() as spy:
            SW.save_state({"open": 4})
        check("DU2.c signal_watch's save_state renames -- load_state returns "
              "{} on failure, so a truncated file forgets every signal Rule 5 "
              "is counting rather than complaining",
              spy.calls == 1 and json.loads(spy.during[0])["open"] == 3,
              "replaces=%d" % spy.calls)
    finally:
        SW.STATE = real
        shutil.rmtree(d, ignore_errors=True)


def chain_checks():
    """The chain is the thing that must survive, and it already does. Measured
    rather than assumed, and pinned so it cannot be quietly downgraded."""
    dbs = sorted(glob.glob(os.path.join(HERE, "node*_prod.db")) +
                 glob.glob(os.path.join(HERE, "node*_run.db")))
    if not dbs:
        not_run("DU3 the node databases are WAL with synchronous=FULL",
                "no node*.db here -- they are gitignored and covenant_one "
                "stages to a temp copy without them. NOT a pass and not a "
                "failure: run this suite in the working tree to measure it.")
        return
    bad = []
    for p in dbs:
        try:
            c = sqlite3.connect("file:%s?mode=ro" % p.replace("\\", "/"), uri=True)
            jm = str(c.execute("PRAGMA journal_mode").fetchone()[0]).lower()
            sy = int(c.execute("PRAGMA synchronous").fetchone()[0])
            c.close()
            if jm != "wal" or sy < 2:
                bad.append("%s journal=%s synchronous=%d" % (os.path.basename(p), jm, sy))
        except sqlite3.Error as e:
            bad.append("%s unreadable: %s" % (os.path.basename(p), e))
    check("DU3.a every node database is WAL with synchronous=FULL -- a "
          "committed block is on the platter before the commit returns",
          not bad, "%d checked; %s" % (len(dbs), bad or "all good"))
    check("DU3.b ...and there is more than one to check, so DU3.a is not "
          "passing on an empty list",
          len(dbs) >= 2, "%d database(s)" % len(dbs))


def main():
    print("DU1 -- writes that survive the power going out\n")
    for name, fn in (("helper", helper_checks), ("call sites", call_site_checks), ("verdicts", verdict_checks),
                     ("chain", chain_checks)):
        try:
            fn()
        except Exception as e:                                   # noqa: BLE001
            import traceback
            traceback.print_exc()
            check("X the %s section ran without raising" % name, False,
                  "%s: %s" % (type(e).__name__, e))
    ok = sum(1 for _, o in results if o)
    print(f"\nDU1: {ok}/{len(results)} passed")
    if UNRUN:
        print(f"{len(UNRUN)} section(s) NOT RUN -- do not read this as covered:")
        for n, why in UNRUN:
            print(f"  - {n}: {why}")
    print("\nNOT CLAIMED: a drive that lies about fsync cannot be made honest "
          "from here. What is checked is that THIS process flushes and renames "
          "atomically.")
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
