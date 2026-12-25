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
  B*   the first passes after a restart, driven through main() with the numbers of the real ones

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
import types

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
    real_tell, g.tell_him = getattr(g, "tell_him", None), lambda text: None      # no case here may write to him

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
    # RESTATED 2026-12-24. D4 read "a huge gap but a LIVE pid is report-only, never revive" and drove it with 9,999 s.
    # That was right while a second watchdog doubled every restart. Since A596 a second one works only when the lock's
    # holder has been silent for WD_HUNG_S and leaves if it wakes, so "never" had become: a hung watchdog stays, for
    # good, with one line in a log nobody reads. D4 now holds for every silence a working watchdog has shown.
    act, why = d(2256, alive=True)
    check("D4 a LIVE pid and the longest silence measured of a watchdog at work (2,256 s) is report-only: slow is not "
          "dead, and a second watchdog would double every restart the first might still make",
          act == "report-only" and "wedged" in why and d(g.GAP_HUNG_S, alive=True)[0] == "report-only", (act, why))
    act, why = d(g.GAP_HUNG_S + 1, alive=True)
    check("D10 past the hung threshold a LIVE pid no longer saves it: a newcomer is started, and the reason says hung",
          act == "revive" and "hung" in why and str(g.GAP_HUNG_S + 1) in why, (act, why))
    check("D11 ...under every other refusal: the cooldown, a source that does not compile, and the day's limit",
          [d(9999, alive=True, age=10)[0], d(9999, alive=True, compiles=False)[0],
           g.decide(9999, 300, True, None, 900, True, hung_today=g.HUNG_A_DAY)[0],
           g.decide(9999, 300, True, None, 900, True, hung_today=g.HUNG_A_DAY - 1)[0]]
          == ["hold", "report-only", "report-only", "revive"], "")
    import covenant_watchdog as W
    check("D12 the threshold is above the one the newcomer itself uses (A596), or it would start and leave again, and above "
          "the longest round measured with the longest repair on top (a Defender update and scan, 900 + 1,800 s)",
          g.GAP_HUNG_S >= W.WD_HUNG_S + 120 and g.GAP_HUNG_S > 2256 + 900 + 1800, (g.GAP_HUNG_S, W.WD_HUNG_S))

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
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:   # a held log file must not end the suite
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
        # 2026-12-24: Windows frees a dead process's lock a moment after its exit, and under a venv the holder is the
        # launcher's child (A479). Without this wait L3 went red in 3 of 6 runs on a busy laptop.
        t_end = time.time() + 20
        while not g.take_guard_lock(lock)[0] and time.time() < t_end:
            time.sleep(0.05)
        g.release_guard_lock(lock)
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

    # ---- H: a watchdog that is alive and hung (2026-12-24) -----------------
    # main() over a log whose last line is old and a PID file that names a LIVE python (this one). revive() and the
    # message to him are stand-ins that count, so nothing is started and nothing is sent.
    def hung(age_s, state=None, passes=1, guard_age=None, cut=0, alive=True, broken=False):
        tmp = tempfile.mkdtemp(prefix="c3h_")
        saved = (g.STATE, g.GUARD_LOG, g.WD_LOG, g.WD_PID, g.node_report, g.revive, g.tell_him, g.time, g.pid_alive, g.WD_SRC)
        started, told = [], []
        try:
            g.STATE = os.path.join(tmp, "guard_state.json")
            g.GUARD_LOG = os.path.join(tmp, "guard.log")
            g.WD_LOG = os.path.join(tmp, "watchdog.log")
            g.WD_PID = os.path.join(tmp, "watchdog.pid")
            with open(g.WD_LOG, "w", encoding="utf-8") as fh:
                fh.write(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - age_s)) + " INFO  last line\n")
            with open(g.WD_PID, "w", encoding="utf-8") as fh:
                fh.write(str(os.getpid()))
            if state is not None:
                g.write_state(state)
            if guard_age is not None:
                open(g.GUARD_LOG, "w").close()
                os.utime(g.GUARD_LOG, (time.time() - guard_age,) * 2)
            g.node_report = lambda: ([5000, 5020, 5060], [])
            g.revive = lambda cmd=None: (started.append(1), 4242)[1]
            g.tell_him = lambda text: told.append(text)
            if not alive:
                g.pid_alive = lambda pid: False
            if broken:
                g.WD_SRC = os.path.join(tmp, "wd_src.py")
                with open(g.WD_SRC, "w", encoding="utf-8") as fh:
                    fh.write("def broken(:\n")
            if cut:                            # the first pass begins `cut` s ago and ends now: the machine slept inside it
                back = [cut]
                g.time = types.SimpleNamespace(time=lambda: time.time() - back[0], strftime=time.strftime, gmtime=time.gmtime)
                g.node_report = lambda: (back.__setitem__(0, 0), ([5000, 5020, 5060], []))[1]
            for _ in range(passes):
                g.main([])
            return started, told, g.read_state(), open(g.GUARD_LOG, encoding="utf-8").read()
        finally:
            (g.STATE, g.GUARD_LOG, g.WD_LOG, g.WD_PID, g.node_report, g.revive, g.tell_him, g.time, g.pid_alive, g.WD_SRC) = saved
            shutil.rmtree(tmp, ignore_errors=True)

    started, told, st, wrote = hung(4956, passes=2)
    check("H1 silent for 82 minutes with its process alive, as long as a round may take: nothing is started or said to him",
          not started and not told and "REPORT-ONLY" in wrote, (started, told, wrote[-200:]))
    started, told, st, wrote = hung(7200, passes=3)
    check("H2 silent for two hours: ONE newcomer over three passes (the cooldown is written first), and he is told once",
          len(started) == 1 and len(told) == 1 and "120 minutes" in told[0] and len(st.get("hung_at", [])) == 1
          and "HOLD" in wrote, (started, told, st, wrote[-300:]))
    now = time.time()
    full = {"last_attempt_epoch": now - 3000, "attempts": 9, "hung_at": [now - 3000 * (i + 1) for i in range(g.HUNG_A_DAY)]}
    started, told, st, wrote = hung(7200, state=full)
    check("H3 the day's limit reached: no more are started, and the log says a person must look",
          not started and not told and "a person must look" in wrote, (started, wrote[-300:]))
    started, told, st, wrote = hung(7200, state=dict(full, hung_at=[now - 90000] * g.HUNG_A_DAY))
    check("H4 ...and yesterday's do not count", len(started) == 1 and len(st["hung_at"]) == 1, (started, st))
    started, told, st, wrote = hung(25200, passes=3, guard_age=25200)
    check("H5 the first passes after seven hours asleep, the guard's own last line as old as the watchdog's: nothing is "
          "started and nothing is said to him", not started and not told and "before this machine woke" in wrote,
          (started, told, wrote[-300:]))
    started, told, st, wrote = hung(25200, state={"awake_since": now - 7200}, guard_age=60)
    check("H6 ...and a watchdog still silent two hours after the wake is hung: one newcomer, and he is told of two hours",
          len(started) == 1 and len(told) == 1 and "120 minutes" in told[0], (started, told, wrote[-300:]))
    started, told, st, wrote = hung(25230, passes=3, guard_age=25260, cut=25200)
    check("H7 seven hours asleep in the MIDDLE of a pass: it writes nothing, so the next one still sees the hole and starts "
          "nothing", not started and not told and "before this machine woke" in wrote, (started, told, wrote[-300:]))
    started, told, st, wrote = hung(7200, state=full, alive=False)
    check("H8 a DEAD watchdog is revived on a day that has used up its newcomers, and that revival neither counts as one of "
          "them nor goes to his phone", len(started) == 1 and not told and st["hung_at"] == full["hung_at"], (started, told, st))
    started, told, st, wrote = hung(7200, broken=True)
    check("H9 a hung one whose source no longer compiles: no newcomer that would die at once, and he is not told of one",
          not started and not told and "does not compile" in wrote, (started, told, wrote[-300:]))
    # the real tell_him() and the real screen of the direct line, only the outbox is a file of this case
    import covenant_contact as C
    tmp, say, told = tempfile.mkdtemp(prefix="c3t_"), C.say, hung(7200)[1]
    box = os.path.join(tmp, "outbox.jsonl")
    try:
        C.say = lambda *a, **k: say(*a, outbox=box, refused_log=os.path.join(tmp, "refused.jsonl"), **k)
        real_tell(told[0])
        with open(box, encoding="utf-8") as fh:
            rows = [json.loads(line) for line in fh]
    except Exception as e:                                  # noqa: BLE001
        rows = [repr(e)]
    finally:
        C.say = say
        shutil.rmtree(tmp, ignore_errors=True)
    check("H10 what he is told goes through the direct line's own screen, once, as a message and not as a question",
          len(rows) == 1 and isinstance(rows[0], dict) and rows[0]["text"] == told[0] and rows[0]["kind"] == "message", rows)

    # ---- B: after a restart (laptop audit, 2026-12-24) --------------------
    # Real main() passes over a temp folder. Only the start of the machine, the PID probe, the node probe and the
    # spawn are stand-ins; the numbers of B1 and B2 are those of the restarts of 2026-12-07 and 2026-12-09. Before
    # the change B1 logged "ok ... NO node up" and B2 did too, then held for 15 minutes.
    def passes(line_age, up_for, attempt_age=None, alive=False, broken=False, times=1):
        """(revivals, guard.log) of `times` passes: the last watchdog line is line_age s old, the machine started
        up_for s ago (None: unknown), the last recorded attempt was attempt_age s ago."""
        tmp = tempfile.mkdtemp(prefix="c3b_")
        names = ("STATE", "GUARD_LOG", "WD_LOG", "WD_PID", "WD_SRC", "node_report", "revive", "pid_alive", "boot_epoch")
        saved = {n: getattr(g, n, None) for n in names}
        started, t0 = [], time.time()
        try:
            for n, f in (("STATE", "guard_state.json"), ("GUARD_LOG", "guard.log"), ("WD_LOG", "watchdog.log"),
                         ("WD_PID", "watchdog.pid"), ("WD_SRC", "wd_src.py")):
                setattr(g, n, os.path.join(tmp, f))
            for path, text in ((g.WD_LOG, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t0 - line_age)) + " INFO  x\n"),
                               (g.WD_PID, "4242\n"), (g.WD_SRC, "def broken(:\n" if broken else "pass\n")):
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(text)
            if attempt_age is not None:
                g.write_state({"last_attempt_epoch": t0 - attempt_age, "attempts": 7})
            g.node_report = lambda: ([], [5000, 5020, 5060])
            g.revive = lambda cmd=None: (started.append(1), 4343)[1]
            g.pid_alive = lambda pid: alive
            g.boot_epoch = lambda now=None: None if up_for is None else t0 - up_for
            for _ in range(times):
                g.main([])
            with open(g.GUARD_LOG, encoding="utf-8") as fh:
                return len(started), fh.read()
        finally:
            for n in names:
                setattr(g, n, saved[n])
            shutil.rmtree(tmp, ignore_errors=True)

    n, log = passes(line_age=51, up_for=22)
    check("B1 22 s after a start, a last line 51 s old was written by a watchdog the restart ended: revived in that "
          "pass, and the log says why", n == 1 and "before this machine last started" in log, (n, log[-150:]))
    n, log = passes(line_age=55, up_for=38, attempt_age=79)
    check("B2 the cooldown of an attempt made BEFORE the start does not hold the first pass after it",
          n == 1, (n, log[-150:]))
    n, log = passes(line_age=55, up_for=38, attempt_age=79, times=3)
    check("B3 ...but the attempt made since the start does: three passes, one watchdog, then HOLD",
          n == 1 and log.count("HOLD: ") == 2, (n, log[-150:]))
    n, log = passes(line_age=224, up_for=86400, attempt_age=241)
    check("B4 with no restart in between the cooldown is as strict as it was", n == 0 and "HOLD: " in log, (n, log[-150:]))
    n, log = passes(line_age=51, up_for=22, alive=True)
    check("B5 a live PID still wins over a line from before the start: a clock set forward looks the same, and a "
          "second watchdog is the worse mistake", n == 0, (n, log[-150:]))
    n, log = passes(line_age=51, up_for=22, broken=True)
    check("B6 a watchdog that does not compile is not revived after a restart either, though the line is under 180 s old",
          n == 0 and "does not compile" in log, (n, log[-150:]))
    n, log = passes(line_age=51, up_for=None)
    check("B7 a start time that cannot be read changes nothing: the old rules hold", n == 0 and "ok: " in log, (n, log[-150:]))
    real = getattr(g, "boot_epoch", None) or (lambda: None)
    a = real()
    time.sleep(0.3)
    b = real()
    check("B8 the real start time is in the past and stands still while the clock moves",
          a is not None and b is not None and a < time.time() and abs(b - a) < 0.2, (a, b))

    p = sum(results)
    print(f"\nC3: {p}/{len(results)} passed")
    return 0 if p == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
