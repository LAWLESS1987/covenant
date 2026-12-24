#!/usr/bin/env python3
"""covenant_watchdog_guard.py -- C3: the one supervisor the watchdog itself
has. Run every few minutes by the OS scheduler; heals ONLY the watchdog.

WHY THIS EXISTS. The watchdog heals nodes (3 strikes, start_node) and nothing
heals the watchdog: at 2026-08-24T08:03:12Z it died silently and the last line
it ever wrote said both nodes were healthy. Until now the only remedy was the
full restart chain -- stop everything, verify, start everything -- which is a
sledgehammer for a dead monitor beside a healthy chain. The operator's
direction (2026-08-29): "nodes and watchdog should heal each other to avoid
restarts." So: watchdog heals nodes, THIS heals the watchdog, and the OS
scheduler -- the one layer that survives everything short of the machine --
runs this. No layer restarts the whole chain.

HOW DEATH IS DETECTED. P16's way, the only honest way: the timestamp gap in
logs/watchdog.log against the watchdog's own stated silence contract. The
last line of a dead watchdog always looks ordinary (measured, 08-24), so the
GAP is the signal, never the content. The gap threshold here (GAP_DEAD_S) is
deliberately far above the contract floor: a guard that revives a slow
watchdog creates the duplicate it exists to prevent.

WHAT IT WILL NOT DO, and the guards that make each refusal stick:
  * spawn a second watchdog  -- logs/watchdog.pid names the process; if that
    PID is alive and is a python running covenant_watchdog.py, the gap is
    something else (a wedged disk, a stopped clock) and is REPORTED, not
    "fixed" by doubling the restarts-per-death.
  * crash-loop               -- one attempt per COOLDOWN_S, recorded in
    logs/guard_state.json BEFORE the attempt, so even a guard that dies
    mid-spawn cannot retry hot.
  * revive garbage           -- the watchdog source must py_compile first.
    Reviving a watchdog that dies at import turns one death into a loop.
  * touch a node, a database, a key, or the chain -- ever. The watchdog it
    revives does the node-healing, with its own 3-strike judgment.

Output: logs/guard.log (append; the watchdog's own log is never written by
anything but the watchdog -- polluting the P16 signal to announce a rescue
would corrupt the very channel death is read from).

Run:  python covenant_watchdog_guard.py            one check, exit 0/1
      python covenant_watchdog_guard.py --status   report only, never acts
"""
import json
import os
import py_compile
import re
import subprocess
import covenant_quiet                                    # no console window on Windows
covenant_quiet.install()                                 # A204: and for every module this process imports
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__)) or "."
LOGDIR = os.path.join(HERE, "logs")
WD_LOG = os.path.join(LOGDIR, "watchdog.log")
WD_PID = os.path.join(LOGDIR, "watchdog.pid")
WD_SRC = os.path.join(HERE, "covenant_watchdog.py")
GUARD_LOG = os.path.join(LOGDIR, "guard.log")
STATE = os.path.join(LOGDIR, "guard_state.json")
GUARD_LOG_MAX_BYTES = 5 * 1024 * 1024      # A596: it had none (10.0 MB on 2026-12-24)

# 180s, not 300s. The watchdog writes at least every 60s in this
# deployment (its own silence contract says so), and 300s meant tolerating
# five missed rounds before believing it. Retuned 2026-08-29 after a real
# outage: the nodes AND the watchdog died together, so the chain that heals
# nodes was itself the casualty, and every second of detection lag was a
# second the whole system was unattended. Three missed rounds is still well
# clear of a slow round and halves the blind window.
GAP_DEAD_S = int(os.environ.get("COVENANT_GUARD_GAP_DEAD_S", "180"))
COOLDOWN_S = int(os.environ.get("COVENANT_GUARD_COOLDOWN_S", "900"))
# Production API ports, read ONLY to report. See node_report().
NODE_PORTS = (5000, 5020, 5060)

# The watchdog stamps every line "YYYY-MM-DDTHH:MM:SSZ LEVEL ..." (UTC).
_TS = re.compile(r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})Z ")


def node_report():
    """Are the nodes answering? REPORTED, NEVER ACTED ON.

    Why look at all: this guard heals the WATCHDOG, and the watchdog heals
    the NODES. That chain assumed the watchdog dies alone. It does not --
    covenant_prod.bat starts nodes and watchdog in one console group, so a
    single window close or Ctrl+C takes the healer and the healed together
    (measured 2026-08-29: all four gone, ^C in the node log). When that
    happens the guard's log was the only thing still being written, and it
    said nothing about the chain being down.

    Why it does not ACT: restarting nodes is the watchdog's job, with its own
    3-strike judgement and its own knowledge of which node is which. A second
    process restarting nodes on a different rule is two supervisors
    disagreeing about the same machine, which is worse than a slow recovery.
    So this only writes down what it saw, so the log tells the truth about
    the whole system rather than about one process in it.
    """
    import urllib.error
    import urllib.request
    up, down = [], []
    for port in NODE_PORTS:
        try:
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/health", timeout=4):
                up.append(port)
        except (urllib.error.URLError, OSError, ValueError):
            down.append(port)
    return up, down


def glog(msg):
    line = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + " " + msg
    print(line)
    try:
        os.makedirs(LOGDIR, exist_ok=True)
        try:
            import covenant_logkeep
            covenant_logkeep.rotate(GUARD_LOG, GUARD_LOG_MAX_BYTES)       # moved on, never dropped; never raises
        except ImportError:
            pass
        with open(GUARD_LOG, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(line + "\n")
    except OSError:
        pass


# ------------------------------------------------------------ pure sensing --
def last_stamp(text):
    """Newest parseable UTC timestamp in the log text, as epoch seconds, or
    None. Scans from the END: the newest line is the only one that matters
    and a rotated log can be megabytes."""
    for line in reversed(text.splitlines()[-200:]):
        m = _TS.match(line)
        if m:
            y, mo, d, h, mi, s = (int(g) for g in m.groups())
            try:
                import calendar
                return calendar.timegm((y, mo, d, h, mi, s, 0, 0, 0))
            except (ValueError, OverflowError):
                continue
    return None


def decide(gap_s, gap_dead_s, pid_alive, last_attempt_age_s, cooldown_s,
           source_compiles):
    """(action, why) -- the whole decision, pure so it is testable.

    action is one of: "healthy", "hold", "report-only", "revive".
    """
    if gap_s is None:
        return ("report-only", "watchdog log absent or carries no parseable "
                               "timestamp -- nothing to measure a gap against")
    if gap_s <= gap_dead_s:
        return ("healthy", f"last line {int(gap_s)}s old, under the "
                           f"{gap_dead_s}s death threshold")
    if pid_alive:
        return ("report-only", f"gap {int(gap_s)}s but the recorded watchdog "
                               f"PID is alive -- a wedged process is not a "
                               f"dead one; doubling it doubles every restart "
                               f"it might still make")
    if last_attempt_age_s is not None and last_attempt_age_s < cooldown_s:
        return ("hold", f"gap {int(gap_s)}s and no live PID, but the last "
                        f"revival attempt was {int(last_attempt_age_s)}s ago "
                        f"(< {cooldown_s}s) -- a guard without a cooldown is "
                        f"a crash-loop amplifier")
    if not source_compiles:
        return ("report-only", "covenant_watchdog.py does not compile -- "
                               "reviving it turns one death into a loop; a "
                               "human or a session must fix the source")
    return ("revive", f"gap {int(gap_s)}s, no live watchdog PID, cooldown "
                      f"clear, source compiles")


# --------------------------------------------------------------- os probes --
def pid_alive_windows(pid):
    """Is PID alive AND a python process? tasklist, stdlib only."""
    try:
        out = covenant_quiet.run(
            ["tasklist", "/FI", f"PID eq {int(pid)}", "/FO", "CSV",
             "/NH"], capture_output=True, text=True, timeout=30).stdout
        return "python" in out.lower()
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return False


def pid_alive_posix(pid, proc="/proc"):
    """Is PID alive AND a python process? /proc, stdlib only (A492).

    Under Linux pid_alive_windows answered False for a live python -- tasklist
    does not exist, and the OSError reads as "not alive" -- so a guard
    scheduled there would revive a watchdog that is running: the duplicate it
    exists to prevent. Same question, asked of /proc/PID/cmdline: alive, and
    argv[0] names a python. `proc` is for the tests."""
    try:
        with open(os.path.join(proc, str(int(pid)), "cmdline"), "rb") as fh:
            argv = fh.read().split(b"\0")
    except (OSError, ValueError):
        return False
    return bool(argv) and b"python" in os.path.basename(argv[0]).lower()


def pid_alive(pid):
    """The platform's answer; the guard calls only this."""
    return pid_alive_windows(pid) if os.name == "nt" else pid_alive_posix(pid)


# A566 (2026-12-18): ONE GUARD PASS AT A TIME. Two scheduled tasks run this guard every two minutes:
# CovenantGuard (Interactive, the signed-in session) and, since 2026-12-07, CovenantGuard-Boot (S4U, session 0,
# so the laptop comes back with nobody signed in). At the 2026-12-11 17:32Z reboot both read "no live watchdog
# PID" four seconds apart and each revived one (pids 15860 and 16756, both logged as attempt #66): two watchdogs
# restarted every node twice, and each tended the seal service, which left two seal services LISTENING on
# 127.0.0.1:8433 for a week. The cooldown file could not stop it: each pass read it before the other wrote it.
# An OS lock held from the reading of the PID and the cooldown to the spawn closes that window, and it holds
# across logon sessions, which A160's twin check (it matches command lines) cannot see into.
# Pattern copied from rolling_restart.take_lock (A459): a non-blocking exclusive OS lock, a file that is never
# moved or removed, a handle that is not inherited, the lock byte past the holder note. The file sits beside
# STATE, so a suite that points STATE at a temp folder never touches the live lock.
_LOCK_BYTE = 1 << 20
_HELD = {}


def _guard_lock_path():
    return os.path.join(os.path.dirname(os.path.abspath(STATE)), "guard.lock")


def take_guard_lock(path=None):
    """(True, "") when this pass now holds the guard lock; (False, who holds it) when another pass does.
    The OS drops the lock when the holder exits or dies, so a crashed pass never blocks the next one."""
    path = path or _guard_lock_path()
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    try:
        fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
        os.set_inheritable(fd, False)
        fh = os.fdopen(fd, "r+b")
    except OSError as exc:
        return False, "the lock file could not be opened (%s)" % (exc,)
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(_LOCK_BYTE)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fh.close()
        note = {}
        try:
            with open(path, "rb") as nf:
                note = json.loads(nf.read(4096).decode("utf-8", "replace") or "{}")
        except (OSError, ValueError):
            pass
        note = note if isinstance(note, dict) else {}
        return False, "pid %s since %s" % (note.get("pid", "?"), note.get("t", "?"))
    fh.seek(0)
    fh.truncate()
    fh.write(json.dumps({"pid": os.getpid(), "t": time.strftime("%Y-%m-%dT%H:%M:%S%z")}).encode("utf-8"))
    fh.flush()
    _HELD[path] = fh
    return True, ""


def release_guard_lock(path=None):
    """Drop the lock if this process holds it. The file stays (never moved or removed)."""
    fh = _HELD.pop(path or _guard_lock_path(), None)
    if fh is None:
        return False
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(_LOCK_BYTE)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    except OSError:
        pass
    try:
        fh.close()
    except OSError:
        pass
    return True


def read_state():
    try:
        with open(STATE, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def write_state(d):
    """Persist the cooldown before any spawn; propagate failure to the guard."""
    import tempfile
    # Same directory for atomic replacement. A failed attempt leaves its pending
    # record for inspection rather than replacing the last valid cooldown.
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="\n", dir=os.path.dirname(os.path.abspath(STATE)),
        prefix="guard_state.", suffix=".pending", delete=False
    ) as fh:
        json.dump(d, fh, indent=1)
        fh.flush()
        os.fsync(fh.fileno())
        pending = fh.name
    os.replace(pending, STATE)


def revive(cmd=None):
    """Spawn the watchdog as a survivor: its own process group, a HIDDEN
    console (A204d: the venv shim's child inherits it -- a detached shim
    gave it a window at 16:16:01 on 2026-09-21), out of this job when
    allowed, stdout to its own file. Never waits on it. `cmd` is for the
    suite only, so the flags can be checked without starting a watchdog."""
    py = os.path.join(HERE, ".venv", "Scripts", "python.exe")
    if not os.path.exists(py):
        py = sys.executable
    # A479 (2026-11-23): this opened logs/watchdog-stdout.log without making logs/, so on a fresh clone revive()
    # raised FileNotFoundError; in the sweep an earlier suite happened to make the folder first (C3 R5).
    os.makedirs(LOGDIR, exist_ok=True)
    out = open(os.path.join(LOGDIR, "watchdog-stdout.log"), "a",
               encoding="utf-8", errors="replace")
    try:
        p = covenant_quiet.popen_survivor(cmd or [py, WD_SRC], cwd=HERE, stdout=out, stderr=out)
    finally:
        out.close()        # the child holds its own handle; the guard kept this one open for its whole life (A479)
    return p.pid


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    status_only = "--status" in argv

    text = ""
    try:
        with open(WD_LOG, encoding="utf-8", errors="replace") as fh:
            try:
                fh.seek(0, 2)
                fh.seek(max(0, fh.tell() - 65536))
            except OSError:
                pass
            text = fh.read()
    except OSError:
        pass
    stamp = last_stamp(text)
    gap = (time.time() - stamp) if stamp is not None else None

    # A566: everything from reading the PID and the cooldown to the spawn runs under the guard lock, so the
    # Interactive and the S4U guard (two logon sessions) can never both revive. A pass that finds it held does
    # nothing this round: the holder is already deciding, and the next pass is two minutes away.
    got, holder = take_guard_lock()
    if not got:
        glog(f"HOLD: another guard pass holds the guard lock ({holder}) -- one pass at a time (A566)")
        return 0
    try:
        pid, alive = None, False
        try:
            with open(WD_PID, encoding="utf-8") as fh:
                pid = int(fh.read().strip())
            alive = pid_alive(pid)
        except (OSError, ValueError):
            pass

        state = read_state()
        last_attempt = state.get("last_attempt_epoch")
        attempt_age = (time.time() - last_attempt) if last_attempt else None

        compiles = True
        if gap is not None and gap > GAP_DEAD_S and not alive:
            try:
                py_compile.compile(WD_SRC, doraise=True)
            except Exception as e:                              # noqa: BLE001
                compiles = False
                glog(f"WATCHDOG SOURCE BROKEN: {type(e).__name__}: {e}")

        action, why = decide(gap, GAP_DEAD_S, alive, attempt_age, COOLDOWN_S,
                             compiles)

        # What the nodes are doing, on every pass, whatever the verdict about
        # the watchdog. A guard that reports the supervisor as healthy while the
        # three things it supervises are dead is technically correct and
        # practically useless.
        up, down = node_report()
        if down:
            glog(f"NODES DOWN {down} (up {up or 'none'}) -- not this guard's to "
                 f"restart; the watchdog owns that, with its 3-strike judgement")

        if action == "healthy":
            # Quiet on the console, one line in the file: a guard that logs
            # nothing cannot prove IT ran, and a dead guard beside a dead
            # watchdog is the 08-24 silence one layer up.
            glog(f"ok: {why}" + (f" | nodes up {up}" if up else " | NO node up"))
            return 0 if not down else 1
        if status_only or action in ("hold", "report-only"):
            glog(f"{action.upper()}: {why}")
            return 0 if action == "hold" else 1
        # revive
        state["last_attempt_epoch"] = time.time()
        state["attempts"] = int(state.get("attempts", 0)) + 1
        try:
            write_state(state)                 # BEFORE the spawn: cooldown is a prerequisite
        except OSError as e:
            glog(f"HOLD: watchdog cooldown not persisted ({type(e).__name__}); no revival attempted")
            return 1
        new_pid = revive()
        glog(f"REVIVED the watchdog (pid {new_pid}): {why} -- attempt "
             f"#{state['attempts']}. The revived process heals the nodes itself; "
             f"this guard touched nothing else.")
        return 0
    finally:
        release_guard_lock()


if __name__ == "__main__":
    sys.exit(main())
