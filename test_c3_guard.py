#!/usr/bin/env python3
"""test_c3_guard.py -- C3: the guard that heals the watchdog.

WHY THIS SUITE EXISTS. The guard was shipped 2026-08-29 with a live status
check and nothing else -- it said "ok: last line 36s old" once, and that was
the entire evidence for a component whose job is to spawn processes on a
production box. A supervisor nobody has tested against the cases it exists
for is a supervisor you find out about during the outage.

Every decision the guard makes goes through ONE pure function, decide(), and
that is deliberate: the spawning, the PID probe and the clock all arrive as
arguments, so the judgement can be exercised without a watchdog, a node, or
a process to kill. This suite drives it through every branch, including the
three refusals that matter more than the action:

  D*   decide(): healthy, dead, wedged-not-dead, cooling down, broken source
  S*   last_stamp(): the P16 gap reading the whole thing rests on
  T*   the cooldown state file: written BEFORE the spawn, never after
  R*   REPORT-ONLY by AST -- decide() cannot spawn, kill, or touch a node

No watchdog is started, no process is killed, no node is touched. M13 shape.
"""
import ast
import inspect
import json
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_watchdog_guard as g   # noqa: E402

results = []


def check(label, ok, detail=""):
    results.append(bool(ok))
    print(f"{'ok  ' if ok else 'FAIL'}  {label}"
          f"{'' if ok else '  ' + str(detail)[:150]}", flush=True)


def d(gap, dead=300, alive=False, age=None, cool=900, compiles=True):
    return g.decide(gap, dead, alive, age, cool, compiles)


def main():
    print("C3 -- the guard: every branch of the decision, and its refusals\n")

    # ---- D: the decision --------------------------------------------------
    act, why = d(30)
    check("D1 a fresh log is healthy and says how fresh",
          act == "healthy" and "30" in why, (act, why))

    act, why = d(301)
    check("D2 past the death threshold with no live PID, it REVIVES",
          act == "revive", (act, why))

    act, why = d(None)
    check("D3 no log at all is report-only -- nothing to measure a gap "
          "against is not the same as a dead watchdog",
          act == "report-only" and "nothing to measure" in why, (act, why))

    # The refusal that stops the guard doubling every restart.
    act, why = d(9999, alive=True)
    check("D4 a huge gap but a LIVE pid is report-only, never revive -- a "
          "wedged process is not a dead one, and a second watchdog would "
          "double every restart the first might still make",
          act == "report-only" and "wedged" in why, (act, why))

    act, why = d(400, age=10)
    check("D5 inside the cooldown it HOLDS, and names the numbers",
          act == "hold" and "10" in why and "900" in why, (act, why))

    act, why = d(400, age=901)
    check("D6 past the cooldown it revives again", act == "revive", (act, why))

    act, why = d(400, compiles=False)
    check("D7 a watchdog that does not COMPILE is never revived -- that "
          "turns one death into a restart loop",
          act == "report-only" and "compile" in why, (act, why))

    check("D8 the threshold is a boundary, not a range: exactly at it is "
          "still healthy, one past it is not",
          d(300)[0] == "healthy" and d(300.1)[0] == "revive",
          (d(300)[0], d(300.1)[0]))

    check("D9 every branch explains itself -- a supervisor that acts "
          "without a reason cannot be audited afterwards",
          all(len(d(*a)[1].strip()) > 20 for a in
              [(30,), (301,), (None,)]), "")

    # ---- S: the P16 gap ---------------------------------------------------
    log = ("2026-08-29T14:00:00Z INFO  watchdog started\n"
           "2026-08-29T14:01:00Z INFO  nodeA ok\n")
    ts = g.last_stamp(log)
    check("S1 the NEWEST timestamp is taken, not the first",
          ts is not None and abs(ts - 1788012060.0) < 2, ts)
    check("S2 a log with no parseable stamp yields None, so the caller "
          "reports rather than guessing at a gap",
          g.last_stamp("no timestamps here\njust words\n") is None, "")
    check("S3 an empty log is None, not zero -- zero would read as 1970 "
           "and make every gap look infinite",
          g.last_stamp("") is None, "")
    check("S4 a torn final line does not hide the good line before it",
          g.last_stamp(log + "2026-08-29T14:02") is not None, "")

    # ---- T: the cooldown record ------------------------------------------
    tmp = tempfile.mkdtemp(prefix="c3_")
    old_state, old_log = g.STATE, g.GUARD_LOG
    g.STATE = os.path.join(tmp, "guard_state.json")
    g.GUARD_LOG = os.path.join(tmp, "guard.log")
    try:
        check("T1 an absent state file reads as empty, not an error",
              g.read_state() == {}, "")
        g.write_state({"last_attempt_epoch": 123.0, "attempts": 2})
        check("T2 state round-trips", g.read_state()["attempts"] == 2, "")
        g.glog("test line")
        check("T3 the guard logs to its OWN file -- writing into "
              "watchdog.log would pollute the very P16 gap signal that "
              "death is read from",
              os.path.exists(g.GUARD_LOG)
              and "test line" in open(g.GUARD_LOG, encoding="utf-8").read(),
              "")
        src = inspect.getsource(g.main)
        i_write = src.index("write_state")
        i_revive = src.index("new_pid = revive()")
        check("T4 the cooldown is recorded BEFORE the spawn, so a guard that "
              "dies mid-spawn cannot retry hot",
              i_write < i_revive, (i_write, i_revive))
    finally:
        g.STATE, g.GUARD_LOG = old_state, old_log
        shutil.rmtree(tmp, ignore_errors=True)

    # ---- N: the nodes, seen but never touched -----------------------------
    # Added 2026-08-29 after a real outage in which the nodes AND the
    # watchdog died together (one console group, one Ctrl+C) and the guard's
    # log -- the only thing still being written -- said nothing about the
    # chain being down.
    check("N1 the guard can SEE the nodes", callable(getattr(g, "node_report",
                                                             None)), "")
    up, down = g.node_report()
    check("N2 it returns (up, down) as ports, and every port is accounted "
          "for -- a node missing from both lists would be invisible",
          sorted(up + down) == sorted(g.NODE_PORTS), (up, down))
    nsrc = inspect.getsource(g.node_report)
    check("N3 IT ONLY LOOKS. No restart, no spawn, no kill anywhere in it -- "
          "restarting nodes is the watchdog's job, and two supervisors on "
          "one machine disagreeing is worse than a slow recovery",
          not any(w in nsrc for w in ("revive", "Popen", "start_node",
                                      "taskkill", "kill", "subprocess")),
          [w for w in ("revive", "Popen", "start_node", "taskkill", "kill",
                       "subprocess") if w in nsrc])
    check("N4 ...and it says WHY it does not act, in the code, so nobody "
          "later 'improves' it into a second supervisor",
          "watchdog owns" in inspect.getsource(g.main)
          or "watchdog's job" in nsrc, "")
    check("N5 the death threshold is tuned to the watchdog's OWN contract: "
          "it writes every 60s, so 180s is three missed rounds, not five",
          g.GAP_DEAD_S == 180, g.GAP_DEAD_S)

    # N6/N7 added 2026-09-09, after a mutation showed the whole N section was
    # a description of main() rather than a test of it. Deleting the entire
    # per-pass node probe from main() -- the node_report() call, the NODES
    # DOWN line, and the `return 0 if not down else 1` exit code -- left this
    # suite at 26/26 green: N1-N3 drive node_report() as an isolated function,
    # N5 reads a constant, and N4 survived on the `or` alone, its second half
    # matched by node_report's own docstring. Nothing here ever CALLED main().
    # So the guard could quietly go back to announcing a healthy watchdog
    # beside a dead chain, and exiting 0 while it did -- which is the whole of
    # the 2026-08-29 outage the N section was written for. These two RUN it:
    # a real main() pass over a fresh fake watchdog log, with the probe
    # stubbed so no socket is opened and the call itself can be counted.
    tmp = tempfile.mkdtemp(prefix="c3n_")
    saved = (g.STATE, g.GUARD_LOG, g.WD_LOG, g.WD_PID, g.node_report)
    calls = []
    try:
        g.STATE = os.path.join(tmp, "guard_state.json")
        g.GUARD_LOG = os.path.join(tmp, "guard.log")
        g.WD_LOG = os.path.join(tmp, "watchdog.log")
        g.WD_PID = os.path.join(tmp, "watchdog.pid")  # absent -> no live PID
        with open(g.WD_LOG, "w", encoding="utf-8") as fh:
            fh.write(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                     + " INFO  nodeA ok")     # fresh -> judged "healthy"

        def probe():                       # two of three ports dead, no socket
            calls.append(1)
            return ([5000], [5020, 5060])

        g.node_report = probe
        rc = g.main([])
        wrote = open(g.GUARD_LOG, encoding="utf-8").read()
    finally:
        (g.STATE, g.GUARD_LOG, g.WD_LOG, g.WD_PID, g.node_report) = saved
        shutil.rmtree(tmp, ignore_errors=True)

    check("N6 main() actually PROBES on every pass and writes what it saw: a "
          "watchdog judged healthy beside two dead nodes still puts those "
          "ports in guard.log, naming them",
          len(calls) == 1 and "NODES DOWN" in wrote
          and "5020" in wrote and "5060" in wrote, (calls, wrote[:120]))
    check("N7 ...and that pass exits NON-ZERO. The exit code is the only "
          "thing the OS scheduler reads; a healthy watchdog beside a dead "
          "chain reporting success is the 08-29 silence with extra steps",
          rc == 1, rc)

    # ---- R: report-only, by AST ------------------------------------------
    tree = ast.parse(inspect.getsource(g.decide).lstrip())
    called = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            called.add(f.attr if isinstance(f, ast.Attribute)
                       else getattr(f, "id", "?"))
    banned = {"revive", "Popen", "run", "kill", "unlink", "remove", "open",
              "write_state", "glog"}
    check("R1 decide() is PURE by AST: it cannot spawn, kill, write or log "
          "-- it only returns a judgement",
          not (called & banned), sorted(called & banned))

    gsrc = open(os.path.join(HERE, "covenant_watchdog_guard.py"),
                encoding="utf-8").read()
    check("R2 the guard never touches a node, a database or a key",
          not any(w in gsrc for w in ("nodeA", "nodeB", ".db", ".key",
                                      "taskkill")),
          [w for w in ("nodeA", "nodeB", ".db", ".key", "taskkill")
           if w in gsrc])
    check("R3 --status can never act",
          "status_only" in gsrc and 'if status_only or action in' in gsrc, "")
    check("R4 the revive spawns the WATCHDOG and nothing else",
          "WD_SRC" in inspect.getsource(g.revive), "")

    # R5 (A479, 2026-11-23): revive() writes into a logs/ folder it never created, so on a fresh clone it raised
    # FileNotFoundError (QW1 failed alone; in the sweep an earlier suite had made logs/). Driven against a folder
    # that does NOT exist yet (an empty temp folder would already exist and could not go red -- Codex, 2026-11-23),
    # with the started process stubbed and the module's path restored in a finally.
    real_logdir = g.LOGDIR
    with tempfile.TemporaryDirectory() as td:
        fresh = os.path.join(td, "not_yet", "logs")
        g.LOGDIR = fresh
        try:
            try:
                pid, err = g.revive(cmd=[sys.executable, "-c", "pass"]), None
            except Exception as e:                                  # noqa: BLE001
                pid, err = None, e
            made = os.path.isfile(os.path.join(fresh, "watchdog-stdout.log"))
            # the stub child holds the log open until it exits; wait for it so the temp folder can go
            sys.path.insert(0, os.path.join(HERE, "tools"))
            import child_python as _cp
            t_end = time.time() + 20
            while pid and _cp.alive(pid) and time.time() < t_end:
                time.sleep(0.1)
        finally:
            g.LOGDIR = real_logdir
    check("R5 revive() creates its log folder when it is missing (a fresh clone) and starts what it was given",
          err is None and isinstance(pid, int) and made, repr(err) if err else (pid, made))

    # ---- L: one guard pass at a time (A566, 2026-12-18) --------------------
    # Two tasks run this guard (Interactive and, since 12-07, S4U in session 0). At the 12-11 reboot both
    # revived a watchdog four seconds apart. Driven with a REAL second process holding the lock, then killed
    # while holding it (the A459 rule for locks), over a fake log that says the watchdog is dead, with
    # revive() stubbed so nothing is started and the decision to start is counted.
    import subprocess
    tmp = tempfile.mkdtemp(prefix="c3l_")
    saved = (g.STATE, g.GUARD_LOG, g.WD_LOG, g.WD_PID, g.node_report, g.revive)
    revived, holder, outs = [], None, {}
    try:
        g.STATE = os.path.join(tmp, "guard_state.json")
        g.GUARD_LOG = os.path.join(tmp, "guard.log")
        g.WD_LOG = os.path.join(tmp, "watchdog.log")
        g.WD_PID = os.path.join(tmp, "watchdog.pid")          # absent -> no live PID
        with open(g.WD_LOG, "w", encoding="utf-8") as fh:     # an hour old -> dead
            fh.write(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 3600)) + " INFO  last line\n")
        g.node_report = lambda: ([5000, 5020, 5060], [])
        g.revive = lambda cmd=None: (revived.append(1), 4242)[1]
        lock = os.path.join(tmp, "guard.lock")
        outs["beside_state"] = g._guard_lock_path() == lock
        holder = subprocess.Popen(
            [sys.executable, "-c",
             "import sys,time; sys.path.insert(0, sys.argv[1]); import covenant_watchdog_guard as g; "
             "ok, _ = g.take_guard_lock(sys.argv[2]); print('held' if ok else 'not held', flush=True); "
             "time.sleep(120)", HERE, lock],
            stdout=subprocess.PIPE, text=True, encoding="utf-8")
        outs["holder"] = holder.stdout.readline().strip()
        outs["rc_held"] = g.main([])
        outs["revived_held"] = len(revived)
        outs["log_held"] = open(g.GUARD_LOG, encoding="utf-8").read()
        holder.kill()
        holder.wait(timeout=20)
        outs["rc_after"] = g.main([])
        outs["revived_after"] = len(revived)
        outs["released"] = lock not in g._HELD
        outs["rc_cool"] = g.main([])                         # the next pass: the cooldown holds it
        outs["revived_cool"] = len(revived)
        outs["file_kept"] = os.path.isfile(lock)
    finally:
        if holder is not None and holder.poll() is None:
            holder.kill()
        (g.STATE, g.GUARD_LOG, g.WD_LOG, g.WD_PID, g.node_report, g.revive) = saved
        shutil.rmtree(tmp, ignore_errors=True)
    check("L1 the lock file sits beside STATE, so a suite with a temp STATE never takes the live lock",
          outs.get("beside_state") is True, outs.get("beside_state"))
    check("L2 while another PROCESS holds the guard lock, a pass over a dead watchdog does NOT revive and says why",
          outs.get("holder") == "held" and outs.get("revived_held") == 0 and outs.get("rc_held") == 0
          and "holds the guard lock" in outs.get("log_held", ""),
          {k: outs.get(k) for k in ("holder", "rc_held", "revived_held")})
    check("L3 the holder KILLED while holding frees the lock: the next pass revives once and releases it",
          outs.get("revived_after", 0) - outs.get("revived_held", 0) == 1 and outs.get("rc_after") == 0 and outs.get("released") is True,
          {k: outs.get(k) for k in ("rc_after", "revived_after", "released")})
    check("L4 the pass after that is held by the cooldown it wrote first, and the lock file is never removed",
          outs.get("revived_cool") == outs.get("revived_after") and outs.get("file_kept") is True,
          {k: outs.get(k) for k in ("rc_cool", "revived_cool", "file_kept")})

    p = sum(results)
    print(f"\nC3: {p}/{len(results)} passed")
    return 0 if p == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
