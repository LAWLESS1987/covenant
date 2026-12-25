#!/usr/bin/env python3
"""test_model_pid_is_ours.py -- the model keeper ends only its own server, and a record that names none is mended.

WHY. 2026-12-23 at 19:52:12 and 19:52:15 two programs started the model 3 seconds apart (logs/model_server.log). The
first got the port. The second did not and was gone by the first idle stop at 21:04, but its number was the one left in
ops/model_server.json. Every idle stop sent taskkill /T /F to that number: 14 times in a day, the model never put away,
and at 2026-12-24T11:52:10 the number belonged to another program ("The operation attempted is not supported"). The
same had run for ten and a half days from 2026-10-17. adopt() could not mend it: a number, any number, was "already
recorded".

WHAT IT PINS.
  P1  the recorded number is another, living program now: stop() sends it no kill, says so, and keeps the state while
      a server still answers; when none answers, the record goes
  P2  the number and the start are this keeper's own server: the kill is sent, as before; the same file under a number
      that was given out again (another start) gets none
  P3  a program that cannot be read: the kill is sent only if it is the one on the port (A265's orphan)
  P4  _image_of tells a living program, an ended one (even while somebody still holds it), and one it cannot read
  P5  adopt(): a record that is gone, or another program's, gives way to the server on the port when that is ours
  P6  adopt(): a record of a living server of ours, or one that cannot be told, is left alone
  P7  the night of 12-23 from end to end: wrong record, no harm done, mended, then the right server is ended
  P8  a number that is nobody's gets no kill either: it can be given out while taskkill starts
  P9  (Windows) from the check to the end of the kill the number is held, so it cannot become another program's
  P10 a record from before the start was kept: the same file is ended only when it is the one on the port
  P11 start() and adopt() write the start down, and it tells two programs of the same file apart
  P12 the 3B that answers is not put away for being idle; a second one that is not on the port is, and so is every other
      model; COVENANT_MODEL_KEEP=0 is the old rule

Every kill is a recorder. The "other program" is a child of this suite that sleeps; the suite itself ends it.
State and log are temporary.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import covenant_model as M  # noqa: E402

results = []
NAME = M.CANDIDATES[0][0]
REAL_KILL = os.kill                                               # main() puts a recorder there; off Windows Popen uses it too


def check(label, ok, detail=""):
    results.append(bool(ok))
    print("  [%s] %s%s" % ("PASS" if ok else "FAIL", label, "" if ok else "  -- " + str(detail)[:300]), flush=True)


class _Run:
    returncode, stderr, stdout = 0, "", ""


def sleeper():
    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"], stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def there(pid):
    """Windows still knows this number: its program runs, or somebody holds it after its end."""
    import ctypes
    from ctypes import wintypes as w
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype, k.OpenProcess.argtypes = w.HANDLE, [w.DWORD, w.BOOL, w.DWORD]
    k.CloseHandle.argtypes = [w.HANDLE]
    h = k.OpenProcess(0x1000, False, pid)
    if h:
        k.CloseHandle(h)
    return bool(h)


def end(p):
    if p.poll() is None:
        p.terminate() if os.name == "nt" else REAL_KILL(p.pid, 15)
    p.wait(timeout=20)


def main():
    tmp = tempfile.mkdtemp(prefix="modelpid_")
    keep = (M.STATE, M.LOG, M.BIN, M.alive, M.STOP_VERIFY_S, M._listener_pid, os.kill)
    names = ("RUNTIME_LOG", "USED", "pick_model", "_watch_idle", "_slot_busy", "free_gb", "KEEP_LOADED")
    more = {k: getattr(M, k, None) for k in names}
    last_used, stub, real_popen = M._last_used[0], os.environ.pop("COVENANT_MODEL_STUB", None), subprocess.Popen
    real_run = subprocess.run
    kills, up = [], [True]
    other = sleeper()
    time.sleep(0.1)                                               # Linux counts a start in hundredths of a second
    mine = sleeper()
    quiet = lambda *_a: None                                      # noqa: E731

    def run(args, *a, **k):
        if args and str(args[0]).lower() == "taskkill":
            kills.append(int(args[args.index("/PID") + 1]))
            return _Run()
        return real_run(args, *a, **k)

    born = getattr(M, "_born", lambda pid: None)

    def record(pid, start=None, model=NAME):
        with open(M.STATE, "w", encoding="utf-8") as fh:
            json.dump(dict({"pid": pid, "model": model, "started": 0}, **({"born": start} if start else {})), fh)
        kills.clear()
        open(M.LOG, "w").close()

    def state():
        try:
            return json.load(open(M.STATE, encoding="utf-8")).get("pid")
        except OSError:
            return None

    log = lambda: open(M.LOG, encoding="utf-8").read()            # noqa: E731
    runtime = os.path.join(tmp, "llama-server.exe")               # this keeper's runtime: no living program has it
    try:
        M.STATE, M.LOG, M.BIN = os.path.join(tmp, "state.json"), os.path.join(tmp, "model.log"), runtime
        M.STOP_VERIFY_S = 1
        M.alive = lambda: up[0]
        M._listener_pid = lambda port=None: 4242
        M.subprocess.run = run
        os.kill = lambda pid, sig: kills.append(pid)

        record(other.pid)
        ok, why = M.stop(say=quiet)
        check("P1 another program has the recorded number: no kill is sent to it", kills == [], kills)
        check("P1 ...stop() says no, and why", ok is False and "no kill was sent" in why, (ok, why))
        check("P1 ...the state is kept while a server still answers", state() == other.pid, state())
        check("P1 ...the log says STOP FAILED and that nothing was sent", "STOP FAILED" in log() and "no kill was sent" in log(), log())
        up[0] = False
        record(other.pid)
        ok, why = M.stop(say=quiet)
        check("P1 ...and when no server answers, the wrong record goes, still with no kill",
              ok is True and state() is None and kills == [], (ok, why, state(), kills))

        up[0] = True
        told = getattr(M, "_image_of", lambda pid: ("no such check", None))
        M.BIN = told(mine.pid)[1] or runtime                      # the child stands for this keeper's runtime
        record(mine.pid, born(mine.pid))
        M.stop(say=quiet)
        check("P2 this keeper's own server, number and start: the kill is sent, as before", kills == [mine.pid], kills)
        record(mine.pid, "an earlier start")
        ok, why = M.stop(say=quiet)
        check("P2 ...the same file under a number given out again: no kill", kills == [] and "another program" in why, (kills, why))
        record(mine.pid)
        M.stop(say=quiet)
        check("P10 a record without a start, the same file, not the one on the port: no kill", kills == [], kills)
        M._listener_pid = lambda port=None: mine.pid
        M.stop(say=quiet)
        check("P10 ...the one on the port: the kill is sent", kills == [mine.pid], kills)
        M._listener_pid = lambda port=None: 4242
        M.BIN = runtime

        real_image = getattr(M, "_image_of", None)
        M._image_of = lambda pid: ("unreadable", None)
        record(777)
        M.stop(say=quiet)
        check("P3 a program that cannot be read and is not on the port: no kill", kills == [], kills)
        record(4242)
        M.stop(say=quiet)
        check("P3 ...the one on the port that cannot be read: the kill is sent (A265)", kills == [4242], kills)
        ok, why = M.adopt(listener=lambda: 4242, cmdline=lambda pid: (runtime, "x -m " + NAME))
        check("P6 adopt: a recorded server on the port that cannot be read is left alone", ok is False and state() == 4242, (ok, why))
        if real_image:
            M._image_of = real_image

        check("P4 a living program is told, with its path", told(other.pid)[0] == "is" and bool(told(other.pid)[1]), told(other.pid))
        dead = sleeper()
        end(dead)                                                 # ended, and this suite still holds it
        check("P4 an ended one is 'gone', held or not", told(dead.pid) == ("gone", None), told(dead.pid))
        record(dead.pid)
        ok, why = M.stop(say=quiet)
        check("P8 a number that is nobody's: no kill is sent, and stop() says so", kills == [] and "no kill was sent" in why, (kills, why))
        a, b = born(other.pid), born(mine.pid)
        check("P11 the start of a program reads the same twice, and differs between two of the same file",
              bool(a) and a == born(other.pid) and a != b, (a, b))

        ours = lambda pid: (runtime, "%s -m x/%s --port 8081" % (runtime, NAME))      # noqa: E731
        for what, pid in (("whose number is gone", dead.pid), ("that is another program's number now", other.pid)):
            record(pid)
            ok, why = M.adopt(listener=lambda: 4242, cmdline=ours)
            check("P5 adopt: a record %s gives way to our server on the port" % what, ok is True and state() == 4242, (ok, why, state()))
        check("P5 ...and the log names the record it replaced", "a record of pid %d" % other.pid in log(), log())
        record(dead.pid)
        ok, why = M.adopt(listener=lambda: 4242, cmdline=lambda pid: (r"C:\other\llama-server.exe", "x -m " + NAME))
        check("P5 ...but a server that is not ours is still not taken", ok is False and state() == dead.pid, (ok, why, state()))
        M.BIN = told(mine.pid)[1] or runtime
        record(mine.pid, born(mine.pid))
        ok, why = M.adopt(listener=lambda: 4242, cmdline=ours)
        check("P6 adopt: a record of a living server of ours is left alone", (ok, why) == (False, "already recorded") and state() == mine.pid, (ok, why))

        # P7: the winner is `mine`, the loser has ended and its number stands in the record.
        M._listener_pid = lambda port=None: mine.pid
        record(dead.pid)
        M.stop(say=quiet)
        early = list(kills)
        M.adopt(cmdline=lambda pid: (M.BIN, "x -m " + NAME))
        kills.clear()
        M.stop(say=quiet)
        check("P7 the night of 12-23: mended by adopt(), then the server that answers is the one ended",
              mine.pid not in early and kills == [mine.pid], (early, kills, state()))
        check("P11 adopt() wrote its start down", json.load(open(M.STATE, encoding="utf-8")).get("born") == b, state())

        if os.name == "nt":
            third, seen = sleeper(), []
            num = third.pid

            def run_and_end(args, *a, **k):                       # the server ends before the kill arrives
                end(third)
                third._handle.Close()                             # and this suite lets go of it
                seen.append(there(num))
                return _Run()
            record(num, born(num))
            M.subprocess.run = run_and_end
            M.stop(say=quiet)
            M.subprocess.run = run
            check("P9 while the kill is on its way the number stays taken, though its program has ended", seen == [True], seen)

        # P11: the real start(); nothing is launched, `mine` stands for the new server
        class _Child:
            pid = mine.pid

            def poll(self):
                return None
        M.RUNTIME_LOG, M.USED = os.path.join(tmp, "runtime.log"), os.path.join(tmp, "use.stamp")
        M.pick_model, M._watch_idle = (lambda: (os.path.join(tmp, NAME), NAME, 2.6)), (lambda: None)
        M.BIN = runtime
        open(runtime, "wb").close()
        up[0] = False

        def launch(*_a, **_k):
            up[0] = True
            return _Child()
        os.remove(M.STATE)
        M.subprocess.Popen = launch
        ok, why = M.start(say=quiet)
        M.subprocess.Popen = real_popen
        got = json.load(open(M.STATE, encoding="utf-8")) if os.path.exists(M.STATE) else {}
        check("P11 start() writes the number and its start", ok and got.get("pid") == mine.pid and got.get("born") == b, (ok, why, got))

        # P12: the real idle round, ten thousand seconds after the last ask
        M.BIN = told(mine.pid)[1] or runtime
        M._slot_busy, M.free_gb = (lambda: True), (lambda: 8.0)
        M.USED, M._last_used[0] = os.path.join(tmp, "no.stamp"), time.time() - 10000
        M._listener_pid = lambda port=None: mine.pid
        record(mine.pid, b)
        done = M._idle_tick()
        check("P12 the 3B that answers is not put away for being idle", kills == [] and done is True and state() == mine.pid, (kills, done))
        M._listener_pid = lambda port=None: None
        M._idle_tick()
        check("P12 ...nor when the port cannot be read", kills == [], kills)
        M._listener_pid = lambda port=None: 4242
        M._idle_tick()
        check("P12 ...a second one that is not on the port is ended, and only that one", kills == [mine.pid], kills)
        M._listener_pid = lambda port=None: mine.pid
        record(mine.pid, b, model="some-other-model.gguf")
        M._idle_tick()
        check("P12 ...every other model is put away as before", kills == [mine.pid], kills)
        M.KEEP_LOADED = frozenset()
        record(mine.pid, b)
        M._idle_tick()
        check("P12 ...and with nothing in KEEP_LOADED the 3B too, as before", kills == [mine.pid], kills)
        said = []
        for v in ("", "0"):
            env = dict({k: x for k, x in os.environ.items() if k != "COVENANT_MODEL_KEEP"}, **({"COVENANT_MODEL_KEEP": v} if v else {}))
            r = real_run([sys.executable, "-c", "import covenant_model as M; print(sorted(M.KEEP_LOADED))"], cwd=HERE, env=env,
                         capture_output=True, text=True, timeout=60)
            said.append((r.stdout or "").strip())
        check("P12 ...which COVENANT_MODEL_KEEP=0 sets; unset, only the 3B stays", said == [str([NAME]), "[]"], said)
    finally:
        M.subprocess.run = real_run
        M.STATE, M.LOG, M.BIN, M.alive, M.STOP_VERIFY_S, M._listener_pid, os.kill = keep
        M.subprocess.Popen, M._last_used[0] = real_popen, last_used
        for k, v in more.items():
            setattr(M, k, v)
        if stub is not None:
            os.environ["COVENANT_MODEL_STUB"] = stub
        for p in (other, mine):
            end(p)
        shutil.rmtree(tmp, ignore_errors=True)

    ok = sum(results)
    print("\nMODEL PID: %d/%d passed" % (ok, len(results)))
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
