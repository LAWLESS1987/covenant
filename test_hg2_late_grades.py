#!/usr/bin/env python3
"""HG2. Only synthetic ledger files, fixed readings and local spawned writers."""
import multiprocessing as mp
import os
from pathlib import Path
import sys
import tempfile
import types
from unittest.mock import patch

import covenant_highway as H

NAME, DET = "trigger_mirror_sync", "mirror_lag"
START = dict(t="sample", at=100.0, remedy=NAME, detector=DET, before=H.PRESENT, outcome="started")
NOW = 100.0 + H.REMEDIES[NAME]["grade_after_s"]
checks = []


def check(label, passed):
    print("ok" if passed else "FAIL", label)
    checks.append(bool(passed))


def grade(path, state=H.ABSENT, **kwargs):
    return H.grade_started({DET: {"state": state}}, ledger=path, now=NOW, **kwargs)


def competing(path, state, barrier, results):
    # Reading the detector happens AFTER taking the start snapshot.
    def observe():
        barrier.wait(15)
        return {"state": state}
    H.DETECTORS[DET] = observe
    results.put(H.grade_started(ledger=path, now=NOW))


def interrupted(path, after):
    append = H._append_locked

    def stop(*args, **kwargs):
        if after:
            append(*args, **kwargs)
        os._exit(37)
    H._append_locked = stop
    grade(path)


def finish(children):
    for child in children:
        child.join(25)
        if child.is_alive():
            child.kill()
            child.join()
            raise RuntimeError("test writer timed out")
    return [p.exitcode for p in children]


def still_going(work):
    """A667: a full run took 84 minutes and was judged at 60, ten times out of ten that it did end its alarm."""
    name, det = "run_full_sweep", "sweep_not_current"
    entry = H.REMEDIES[name]
    begun = dict(START, remedy=name, detector=det)

    def judge(label, minutes, going, state, earlier=None):
        """`earlier`: what the pass read at its start; `state`: what the detector says when it is asked now."""
        path = work / label
        H.write_ledger(begun, path)
        with patch.object(H, "_sweep_going", going), patch.dict(H.DETECTORS, {det: lambda: {"state": state}}):
            return [g["outcome"] for g in H.grade_started({det: {"state": earlier or state}}, ledger=path, now=100.0 + 60 * minutes)]

    def boom():
        raise OSError("no process list")
    check("still going at 61 minutes: not judged yet", judge("going", 61, lambda: True, H.PRESENT) == [])
    check("ended at 84 minutes and the alarm is gone: fixed", judge("ended", 85, lambda: False, H.ABSENT) == ["fixed"])
    check("the run ended during this pass: the alarm is read again, not taken from before the end",
          judge("anew", 85, lambda: False, H.ABSENT, earlier=H.PRESENT) == ["fixed"])
    check("the alarm is gone at 61 minutes while another run is going: fixed at once, a later alarm cannot undo it",
          judge("gone", 61, lambda: True, H.ABSENT) == ["fixed"])
    path, ran = work / "switched off", []
    H.write_ledger(begun, path)
    with patch.object(H, "_sweep_going", lambda: False), patch.dict(H.DETECTORS, {det: lambda: ran.append(1)}):
        H.grade_started({det: {"state": H.ABSENT, "measured": {"applies_here": False}}}, ledger=path, now=100.0 + 60 * 85)
    check("a detector that is switched off on this machine is not run for a grade", not ran)
    check("ended and the alarm stands: did not fix", judge("stands", 85, lambda: False, H.PRESENT) == ["did not fix"])
    check("whether it is going cannot be told: not judged before the latest time",
          judge("unknown", 85, lambda: None, H.PRESENT) == [] and judge("error", 85, boom, H.PRESENT) == [])
    check("after the latest time it is judged whatever is going",
          judge("late", entry["grade_by_s"] / 60 + 1, lambda: True, H.PRESENT) == ["did not fix"])
    check("after the latest time too, the alarm is read again",
          judge("late anew", entry["grade_by_s"] / 60 + 1, lambda: True, H.ABSENT, earlier=H.PRESENT) == ["fixed"])
    check("every repair that can wait for its work has a latest time and a question that exists",
          all(callable(getattr(H, r["still_going"], None)) and r["grade_by_s"] > r["grade_after_s"]
              for r in H.REMEDIES.values() if "still_going" in r or "grade_by_s" in r))
    asked = []
    path = work / "other"
    H.write_ledger(START, path)
    with patch.object(H, "_sweep_going", lambda: asked.append(1)):
        check("other repairs are judged as before, and nobody is asked", len(grade(path)) == 1 and not asked)
    import covenant_daily
    for label, answer, expect in (("fails", (1, "access denied"), None), ("times out", (None, "timed out after 60s"), None),
                                  ("is empty", (0, ""), False), ("has one", (0, "77 python covenant_one.py"), True)):
        with patch.object(covenant_daily, "_run", lambda *a, _r=answer, **k: _r), patch.object(covenant_daily.os, "name", "nt"):
            check("the process list %s: %s" % (label, expect), H._sweep_going() is expect)
    if os.name == "nt":
        real = covenant_daily._run
        broken = lambda cmd, **k: real([x.replace("Win32_Process", "Win32_NoSuchThing") for x in cmd], **k)   # noqa: E731
        with patch.object(covenant_daily, "_run", broken):
            check("a real error of the process query, on this Windows: unknown", H._sweep_going() is None)
        check("the real process query, on this Windows: a yes or a no", H._sweep_going() in (True, False))
    else:
        check("off Windows a run is never started by this road, and none is seen", H._sweep_going() is False)
        check("off Windows the list is empty", H._sweep_cmdlines() == [])
    with patch.object(H, "_sweep_cmdlines", lambda: None):
        a = H._sweep_going()
    with patch.object(H, "_sweep_cmdlines", lambda: []):
        b = H._sweep_going()
    with patch.object(H, "_sweep_cmdlines", lambda: ["1 python covenant_one.py"]):
        c = H._sweep_going()
    check("unknown, none and one are told apart", (a, b, c) == (None, False, True))


def race(work):
    ctx = mp.get_context("spawn")
    for label, states in (("success", (H.ABSENT, H.ABSENT)), ("failure", (H.PRESENT, H.PRESENT)),
                          ("conflict", (H.PRESENT, H.ABSENT))):
        path = work / label
        H.write_ledger(START, path)
        barrier, results = ctx.Barrier(2), ctx.Queue()
        children = [ctx.Process(target=competing, args=(path, state, barrier, results)) for state in states]
        for child in children:
            child.start()
        exits = finish(children)
        if exits != [0, 0]:
            raise RuntimeError("writer failed: %s" % exits)
        replies = [results.get(timeout=5) for _ in children]
        results.close()
        grades = H.read_ledger(path)[1:]
        check(label + " race has one matching return and one persisted verdict",
              len(grades) == 1 and replies.count([]) == 1 and grades in replies
              and grades[0]["after"] in states and grade(path) == [])
        if label == "failure":
            check("a duplicate miss cannot quarantine", not H.quarantined(NAME, path))
            # Also inspect the instant of grading, before A293 probation could mask a duplicate.
            check("one miss at verdict time", H.quarantine_state(NAME, path, now=NOW) == ("ok", NOW))


def history(work):
    late = dict(at=NOW, t="first", remedy=NAME, detector=DET, started_t=START["t"],
                before=H.PRESENT, after=H.ABSENT, graded_late=True, waited_s=NOW - START["at"], outcome="fixed")
    repeat = dict(late, t="second")
    conflict = dict(repeat, after=H.PRESENT, outcome="did not fix")
    for label, rows, expected in (
            ("one legacy grade", [START, late], (1, 0)),
            ("duplicate display time", [START, late, repeat], (1, 0)),
            ("conflicting evidence", [START, late, conflict], (1, 1)),
            ("ambiguous starts", [START, START, late, repeat], (2, 0)),
            ("elapsed time disambiguates", [dict(START, at=10), START, late, repeat], (1, 0)),
            ("unlinked legacy", [late, repeat], (2, 0)),
            ("unrelated measurements", [START, late, dict(repeat, recurred=True)], (2, 0)),
            ("sync rows", [dict(late, graded_late=False)] * 2, (2, 0))):
        path = work / label
        for row in rows:
            H.write_ledger(row, path)
        saved = path.read_bytes()
        st = H.standing(path)[NAME]
        with patch.dict(sys.modules, covenant_unified_v8=types.SimpleNamespace(CORE_SOURCE_SHA12="stub")), \
                patch.object(H, "sense", return_value={}):
            report = H.report("sample", ledger=path, machine={})["remedies_that_worked_here"][NAME]
        check(label, (st["fixed"], st["did_not_fix"]) == expected ==
              (report["fixed"], report["did not fix"]) and path.read_bytes() == saved)


def one_pass(path, ran, grading=None):
    """A real run_once that sees one condition, with one harmless repair registered for it."""
    def fix(*args, **kwargs):
        ran.append(1)
        return {"ok": True, "detail": "synthetic"}
    reading = {"state": H.PRESENT, "measured": {}}
    repair = dict(H.REMEDIES["rotate_log"], fn=fix)
    with patch.object(H, "DETECTORS", {"log_bloat": lambda health=None: dict(reading)}), \
            patch.object(H, "REMEDIES", {NAME: H.REMEDIES[NAME], "rotate_log": repair}), \
            patch.object(H, "save_last_sense", lambda *a, **k: None), \
            patch.object(H, "grade_started", grading or H.grade_started):
        return H.run_once(dry_run=False, ledger=str(path), cooldown_s=0)


def damaged(work):
    """A595. One line that cannot be read must not stop the pass, nor let a start be credited twice."""
    import time
    bad = b'{"outcome":"fixed","remedy":\n'
    path = work / "damaged-middle"
    H.write_ledger(START, path)
    with open(path, "ab") as fh:
        fh.write(bad)
    H.write_ledger(START, path)
    before = path.read_bytes()
    got = grade(path)
    check("a start after the damaged line is graded under its own line number, the one before it is held",
          [g["started_row"] for g in got] == [3] and grade(path) == [] and path.read_bytes().startswith(before))
    check("the open count agrees with the grader", H.standing(path)[NAME]["started_ungraded"] == 0)
    text, fresh = H.ledger_damage(path, now=NOW)
    check("the damaged line is named, with how many starts it holds", "(line 2)" in text and "1 repair(s)" in text and fresh)
    check("...as news for a day, then as a note", not H.ledger_damage(path, now=NOW + 90000)[1])
    clean = work / "clean"
    H.write_ledger(START, clean)
    check("a whole ledger is not called damaged", H.ledger_damage(clean) is None)

    path, lines = work / "being-written", H._ledger_lines
    H.write_ledger(START, path)
    half = [lines(path) + [None]]                                # what a reader sees while another process writes
    with patch.object(H, "_ledger_lines", lambda p=None: half.pop() if half else lines(p)):
        check("a line still being written is not called damaged", H.ledger_damage(path) is None and not half)

    path = work / "torn"
    H.write_ledger(START, path)
    with open(path, "ab") as fh:
        fh.write(b'{"unfinished":')
    H.write_ledger(dict(START, t="next"), path)
    check("a record written after a torn line is its own line", [r["t"] for r in H.read_ledger(path)] == ["sample", "next"])
    import covenant_onboard as O
    with open(path, "ab") as fh:
        fh.write(b'{"unfinished":')
    O._write_ledger(dict(START, t="onboard"), str(path))
    check("...from the onboarding writer too", H.read_ledger(path)[-1]["t"] == "onboard")
    with open(path, "ab") as fh:
        fh.write(b"\xff\n5\n\n")
    check("bytes that are not text, and a line that is not a record, are passed over", len(H.read_ledger(path)) == 3)

    path, ran = work / "pass-damaged", []
    H.write_ledger(dict(START, at=time.time()), path)
    with open(path, "ab") as fh:
        fh.write(bad)
    alerts, _ = one_pass(path, ran)
    check("the pass says so and still repairs", ran == [1] and any("(line 2)" in a for a in alerts))

    def busy(*args, **kwargs):
        raise TimeoutError("ledger writer busy")
    path, ran = work / "pass-busy", []
    H.write_ledger(START, path)
    alerts, _ = one_pass(path, ran, grading=busy)
    check("a grading failure is told and the repair still runs", ran == [1] and any("not graded this pass" in a for a in alerts))


def main():
    work = Path(tempfile.mkdtemp(prefix="hg2_"))
    race(work)
    history(work)
    path = work / "independent"
    H.write_ledger(START, path)
    H.write_ledger(START, path)
    H.write_ledger(dict(START, at=101.0), path)
    before = path.read_bytes()
    check("unknown and dry reads", grade(path, H.UNKNOWN) == [] and len(grade(path, dry_run=True)) == 2
          and path.read_bytes() == before)
    check("same timestamp, separate starts", len(grade(path)) == 2 and H.standing(path)[NAME]["fixed"] == 2)
    check("younger start still open", grade(path) == [] and H.standing(path)[NAME]["started_ungraded"] == 1)
    check("younger start eligible later", len(H.grade_started({DET: {"state": H.ABSENT}}, path, NOW + 1)) == 1)
    path = work / "limit"
    for _ in range(3):
        H.write_ledger(START, path)
    with patch.object(H, "MAX_GRADED_PER_PASS", 2):
        check("pass cap preserves remaining starts", [len(grade(path)) for _ in range(3)] == [2, 1, 0])

    path = work / "recalibration"
    H.write_ledger(START, path)

    def recalibrating():
        H.recalibrate(NAME, "synthetic", path)
        return {"state": H.ABSENT}
    with patch.dict(H.DETECTORS, {DET: recalibrating}):
        stale = H.grade_started(ledger=path, now=NOW)
    check("recalibration while measuring wins", not stale and [r["outcome"] for r in H.read_ledger(path)]
          == ["started", "recalibrated"])
    H.write_ledger(START, path)
    check("new start after recalibration", len(grade(path)) == 1)

    path = work / "durability"
    H.write_ledger(START, path)
    from covenant_oslock import ledger_writer

    def fail_sync(fd):
        # Another handle must still be excluded at the durability boundary.
        with ledger_writer(path, timeout=0):
            raise AssertionError("writer unlocked before fsync")
    with patch.object(os, "fsync", side_effect=fail_sync):
        try:
            grade(path)
        except TimeoutError:
            check("sync error was surfaced while locked", True)
        else:
            check("sync error was surfaced while locked", False)
    check("uncertain write already present is not retried", grade(path) == [] and len(H.read_ledger(path)) == 2)

    path = work / "inserted"
    H.write_ledger(START, path)

    def add_start():
        H.write_ledger(START, path)
        return {"state": H.ABSENT}
    with patch.dict(H.DETECTORS, {DET: add_start}):
        original = H.grade_started(ledger=path, now=NOW)
    check("concurrent new start gets its own reading",
          [g["started_row"] for g in original + grade(path)] == [1, 2] and grade(path) == [])

    path = work / "bad-link"
    H.write_ledger(START, path)
    H.write_ledger(dict(START, outcome="fixed", graded_late=True, started_row=8, started_t="sample"), path)
    saved = path.read_bytes()
    check("a broken link cannot reopen a legacy pair", not grade(path) and path.read_bytes() == saved)

    if hasattr(H, "_append_locked"):
        for after in (False, True):
            path = work / ("crash_after" if after else "crash_before")
            H.write_ledger(START, path)
            child = mp.get_context("spawn").Process(target=interrupted, args=(path, after))
            child.start()
            check("death %s append releases lock" % ("after" if after else "before"),
                  finish([child]) == [37] and len(grade(path)) == int(not after) and len(H.read_ledger(path)) == 2)
    else:
        check("interruptible commit boundary", False)

    path = work / "sync"
    H.write_ledger(START, path)
    with patch.object(os, "fsync", wraps=os.fsync) as sync:
        check("durable before success", len(grade(path)) == 1 and sync.called)
    for bad in (b'{"unfinished":', b'\xff\n'):
        path = work / ("broken-%d" % len(bad))
        H.write_ledger(START, path)
        with open(path, "ab") as fh:
            fh.write(bad)
        saved = path.read_bytes()
        # Until 2026-12-24 (A595) this expected a ValueError, which also stopped every repair in the pass.
        check("bad record refuses a new grade", grade(path) == [] and path.read_bytes() == saved)
    damaged(work)
    still_going(work)
    print("%d/%d passed" % (sum(checks), len(checks)))
    return int(not all(checks))


if __name__ == "__main__":
    raise SystemExit(main())
