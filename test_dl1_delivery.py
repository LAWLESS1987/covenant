#!/usr/bin/env python3
"""test_dl1_delivery.py -- DL1. The road from a tested repair to the running system says what is true (2026-12-24).

Six places on that road said something else, or said nothing, each found by reading what had been left behind:
  A  the seal service answered on its port with the code of 2026-12-11 while two repairs of its file were on disk;
  B  the commit-time check called a suite that cannot run on this machine a FAIL that "will turn CI red";
  C  the sandbox suite left an endless child behind, which used one processor core for a week;
  D  one timing sample on a shared machine was read as the speed of the code;
  E  the Windows lane on GitHub did not say which suite had failed, and
  F  the check before a push gave a selection of 312 suites 1500 s, the whole sweep 2700, and ended without a result.
Every check here runs the code it is about, from the file it lives in. No node, no model, no network but loopback.

    python test_dl1_delivery.py
"""
import ast
import importlib.util
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
ok = []


def check(name, cond, note=""):
    ok.append(bool(cond))
    print("  %-4s %s%s" % ("ok" if cond else "FAIL", name, "" if cond else "  -- %s" % (note,)), flush=True)


def source_of(path, *names):
    """The named functions and constants of a file, run alone: the file's own code, without starting its suite."""
    text = open(os.path.join(HERE, path), encoding="utf-8").read()
    space = {"os": os, "re": re, "time": time, "TIMEOUT": 0.5}
    for n in ast.parse(text).body:
        name = getattr(n, "name", None) or (n.targets[0].id if isinstance(n, ast.Assign)
                                            and isinstance(n.targets[0], ast.Name) else None)
        if name in names:
            exec(compile(ast.Module([n], []), path, "exec"), space)      # noqa: S102 -- this repository's own code
    return [space.get(n) for n in names]


# ------------------------------------------------------------------ A. the seal service
SERVICE = os.environ.get("DL1_SEAL_SERVICE") or os.path.join(HERE, "sentinel_witness", "seal_service.py")
RUN = """
import inspect, sys
sys.path.insert(0, %r)
import seal_service as S
look = {"look_s": 0.2} if "look_s" in inspect.signature(S.serve).parameters else {}
real = S.make_handler
def make_handler(*a):
    H = real(*a)
    H.timeout = 1.0 if H.timeout and H.timeout <= 120 else None      # a silent caller is let go: here within a second
    return H
S.make_handler = make_handler
S.serve(listen=("127.0.0.1", 0), ready=lambda srv: print("PORT", srv.server_address[1], flush=True), **look)
print("LEFT", flush=True)
"""
TRADER = """
import os, time
def load_config(): return {}
def seal_decision_result(cfg, record):
    here = os.path.dirname(os.path.abspath(__file__))
    if "wait" in record["text"]:                     # this order is answered when the suite says so
        open(os.path.join(here, "asked"), "w").close()
        end = time.monotonic() + 60
        while not os.path.exists(os.path.join(here, "answer")) and time.monotonic() < end:
            time.sleep(0.02)
    return {"ok": True, "admission": "admitted", "tx_id": "t1", "detail": "stub"}
"""
WAIT = 20.0             # the most that is waited for something that takes a second: a stall of this machine is no answer


def until(cond, seconds=WAIT):
    end = time.monotonic() + seconds
    while not cond():
        if time.monotonic() > end:
            return False
        time.sleep(0.05)
    return True


def tree():
    """(root, the service's file, the trader's file): the real service over stand-ins of what an order makes it import."""
    root = tempfile.mkdtemp(prefix="dl1_")
    os.mkdir(os.path.join(root, "sentinel_witness"))
    own = os.path.join(root, "sentinel_witness", "seal_service.py")
    shutil.copyfile(SERVICE, own)
    for name, text in (("covenant_trader.py", TRADER), ("order_claims.py", "def contradictions(*a): return []\n"),
                       ("guards.py", "def preconditions(*a, **k): return []\ndef split_reasons(r): return r, []\n")):
        write(os.path.join(root, name), text)
    return root, own, os.path.join(root, "covenant_trader.py")


def write(path, text, mode="w"):
    with open(path, mode, encoding="utf-8") as fh:
        fh.write(text)


class Service:
    """The real service in a process of its own, over a small tree of stand-ins, on a free port."""
    def __init__(self):
        self.root, self.own, self.trader = tree()
        self.p = subprocess.Popen([sys.executable, "-B", "-c", RUN % os.path.dirname(self.own)], cwd=self.root,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                  creationflags=NOWIN)
        self.port = int(self.p.stdout.readline().split()[1])

    def ask(self, note="buying a little"):
        body = json.dumps({"venue": "kraken", "symbol": "XRP", "side": "buy", "amountUsd": 5, "note": note}).encode()
        req = urllib.request.Request("http://127.0.0.1:%d/seal" % self.port, data=body,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=4 * WAIT) as r:
            return json.loads(r.read())

    def listening(self):
        try:
            socket.create_connection(("127.0.0.1", self.port), timeout=1).close()
            return True
        except OSError:
            return False

    def left(self, seconds=WAIT):
        try:
            return self.p.wait(timeout=seconds) == 0
        except subprocess.TimeoutExpired:
            return False

    def close(self):
        if self.p.poll() is None:
            self.p.kill()
        out = self.p.communicate(timeout=20)[0]
        shutil.rmtree(self.root, ignore_errors=True)
        return out


def add_line(path):
    write(path, "# a repair\n", "a")


def looks(*steps, files=lambda look, own, trader: {own, trader}, stdout=None):
    """The service's own keeper, look by look, a minute apart by a clock of this suite's: steps[i](trader's file, the time)
    runs half a minute before look i+1, and files() says what is imported by then. The number of the look at which it
    leaves; 0 when it stays; what it raised when it died."""
    root, own, trader = tree()
    start = clock = float(int(time.time()) - 86400)
    out = sys.stdout
    try:
        for f in (own, trader):
            os.utime(f, (start - 3600,) * 2)                     # written long before the service started
        spec = importlib.util.spec_from_file_location("dl1_seal_service", own)
        S = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(S)
        S.STARTED_AT, S.time = start, type("Clock", (), {"time": staticmethod(lambda: clock)})
        n, left = 0, []

        class Stop:
            def wait(self, seconds):
                nonlocal n, clock
                if n == len(steps):
                    return True
                clock += seconds / 2
                steps[n](trader, clock)
                clock += seconds / 2
                n += 1
                return False
        srv = type("Srv", (), {"shutdown": lambda self: left.append(n)})()
        sys.stdout = stdout or io.StringIO()
        S.keeper(srv, Stop(), files=lambda: files(n, own, trader))
        return left[0] if left else 0
    except Exception as e:                                       # noqa: BLE001 -- its death is the finding
        return "%s: %s" % (type(e).__name__, e)
    finally:
        sys.stdout = out
        shutil.rmtree(root, ignore_errors=True)


print("DL1 -- from a tested repair to the running system")
s = Service()
try:
    first = s.ask()
    check("A1 the service answers, and stays while nothing changes", first.get("sealed") is True and not s.left(1.5), first)
    add_line(s.own)
    gone = s.left()
    check("A2 a repair of its own file on disk ends the old process, so the watchdog can start the new code", gone,
          "still running %d s (%d looks) after its file changed" % (WAIT, WAIT * 5))
finally:
    said = s.close()
check("A3 ...and it says why", "seal_service.py changed on disk; stepping down" in said and "LEFT" in said, said[-300:])

s = Service()
try:
    s.ask()
    time.sleep(0.6)
    add_line(s.trader)
    check("A4 a repair of a file the first order made it import counts too", s.left(), "still running after %d s" % WAIT)
finally:
    s.close()

s = Service()
try:
    got = {}
    t = threading.Thread(target=lambda: got.update(s.ask("please wait")))
    t.start()
    begun = until(lambda: os.path.exists(os.path.join(s.root, "asked")))
    add_line(s.own)
    closed = until(lambda: not s.listening())                    # it has stepped down, with that order still unanswered
    write(os.path.join(s.root, "answer"), "")
    t.join(WAIT)
    check("A5 an order being answered when it steps down still gets its answer",
          begun and closed and got.get("sealed") is True and s.left(), (begun, closed, got))
finally:
    s.close()


s = Service()
try:
    silent = socket.create_connection(("127.0.0.1", s.port), timeout=WAIT)      # connects, and says nothing
    add_line(s.own)
    check("A6 a caller that says nothing cannot keep it from leaving", s.left(), "still running after %d s" % WAIT)
    silent.close()
finally:
    s.close()


def nothing(_trader, _now):
    pass


def put(text, dated=0):
    def step(trader, now):
        write(trader, text)
        os.utime(trader, (now + dated,) * 2)
    return step


def no_memory(look, own, trader):
    if look == 1:
        raise MemoryError("the first look")
    return {own, trader}


def later(look, own, trader):                                    # the first order comes after the first look
    return {own, trader} if look > 1 else {own}


def one_gone(_look, own, trader):                                # what the order imported, and a file that is there no more
    return {own, trader, os.path.join(os.path.dirname(trader), "gone.py")}


def held(trader, _now):                                          # a folder in its place cannot be read either
    os.remove(trader)
    os.mkdir(trader)


def free(trader, now):
    os.rmdir(trader)
    put("a = 1\n", dated=-86400)(trader, now)


class Gone:
    def write(self, _text):
        raise OSError("the console is gone")
    flush = write


MARKERS = put("<<<<<<< HEAD\na = 1\n=======\na = 2\n>>>>>>> main\n")
for name, want, r in (
    ("A7 a file that is still being written is not the new code: it leaves when the file has settled", 5,
     looks(nothing, put("a = 1\n"), put("a = 2\n"), put("a = 3\n"), nothing, nothing)),
    ("A8 nor is one that cannot be compiled (a merge stopped half way): the code that works stays until it can", 6,
     looks(nothing, MARKERS, nothing, nothing, put("a = 2\n"), nothing, nothing)),
    ("A9 a look that fails (no memory, for one) is only a look, and the next ones count", 3,
     looks(nothing, put("a = 1\n"), nothing, nothing, files=no_memory)),
    ("A10 a file written after the start and imported after that has not changed", 0,
     looks(put("a = 1\n"), nothing, nothing, nothing, files=later)),
    ("A11 one that was imported and written between the same two looks may have, so it leaves", 3,
     looks(nothing, put("a = 1\n"), nothing, nothing, files=later)),
    ("A12 one dated tomorrow says nothing about that, so it stays", 0,
     looks(nothing, put("a = 1\n", dated=86400), nothing, nothing, files=later)),
    ("A13 it leaves although nobody can read why any more", 3,
     looks(nothing, put("a = 1\n"), nothing, nothing, stdout=Gone())),
    ("A14 a file that is gone, or held by another program when it is first seen, has no say; the rest is still watched", 6,
     looks(held, free, nothing, nothing, put("a = 2\n"), nothing, nothing, files=one_gone))):
    check(name, r == want, "%r instead of %r" % (r, want))

# ------------------------------------------------------------------ B. the commit-time check
sys.path.insert(0, os.path.join(HERE, "tools"))
import stage_check as SC  # noqa: E402


def stage(results):
    said = []
    P = type("P", (), {})

    def run(t, _w):
        p = P()
        p.returncode, p.stdout = results[t]
        return p
    out = SC.check(list(results), stage=lambda say: "/tmp/w", clean=lambda w: None, run=run, say=said.append)
    return out, said


IDLE = {"test_x.py": (2, "X-LIVE: NOT RUN -- something already answers on [5000]; run this with the chain stopped\n"),
        "test_y.py": (2, "NO RESULT: this Python's cryptography package has no HPKE\n")}
out, said = stage(IDLE)
check("B1 a suite that says it could not run here is said to be not run, and no red CI is foretold",
      not any("FAIL" in x or "CI will be red" in x for x in said) and sum("not run test_" in x for x in said) == 2, said)
check("B2 ...and it is not a pass: its result stays False, and it is named once more at the end",
      not any(v[0] for v in out.values()) and any("not a pass" in x and "test_x.py, test_y.py" in x for x in said), (out, said))
off = "test_c2_watchdog_live.py"
out, said2 = stage({off: (2, "C2-LIVE: NOT RUN -- something already answers on [5000]\n")})
check("B2b a suite that no runner runs is said to be measured nowhere; the others are not",
      any("no runner runs " + off in x for x in said2) and not any("no runner runs" in x for x in said), (said2, said))
out, said = stage(dict(IDLE, **{"test_z.py": (1, "Z: 4/5 passed\n")}))
check("B3 a real failure beside them is still said loudly", any("FAIL test_z.py" in x for x in said)
      and any("CI will be red" in x for x in said), said)
out, said = stage({"test_z.py": (1, "Z: 4/5 passed, 1 NOT RUN\n")})
check("B4 a suite that ran and failed cannot hide behind the words", any("FAIL test_z.py" in x for x in said)
      and any("CI will be red" in x for x in said), said)
out, said = stage({"test_z.py": (2, "Traceback: boom\n")})
check("B5 nor behind the exit code alone", any("FAIL test_z.py" in x for x in said), said)
d = tempfile.mkdtemp(prefix="dl1b_")
try:
    shutil.copy(os.path.join(HERE, "test_cx1_app_csrf.py"), d)
    write(os.path.join(d, "covenant_app.py"), "def broken(:\n")
    p = subprocess.run([sys.executable, "-B", "test_cx1_app_csrf.py"], cwd=d, capture_output=True, text=True, encoding="utf-8",
                       timeout=60, creationflags=NOWIN)
    out, said = stage({"test_cx1_app_csrf.py": (p.returncode, p.stdout)})
    check("B6 a suite that could not run because the code it tests does not import has found a fault, and CI is red on it",
          any("FAIL test_cx1" in x for x in said) and any("CI will be red" in x for x in said), said)
finally:
    shutil.rmtree(d, ignore_errors=True)

# ------------------------------------------------------------------ C. the sandbox suite's endless child
spinner, spin_s = source_of("test_a274_win_job_sandbox.py", "spinner", "SPIN_S")
d = tempfile.mkdtemp(prefix="dl1c_")
try:
    pidfile = os.path.join(d, "child.pid")
    child = subprocess.Popen([sys.executable, "-c", spinner(pidfile, 1.0) if spinner else "while True: pass"], creationflags=NOWIN)
    try:
        rc = child.wait(timeout=15)
    except subprocess.TimeoutExpired:
        rc = "still running after 15 s"
        child.kill()
        child.wait(10)
    check("C1 the child that spins ends by itself, so no way of ending the suite can leave it behind", rc == 0, rc)
    check("C2 ...after noting its pid, which the suite needs", os.path.exists(pidfile))
finally:
    shutil.rmtree(d, ignore_errors=True)
outer = max(ast.literal_eval(re.search(r"^OUTER = (\{.*\})$", open(os.path.join(HERE, "test_a274_win_job_sandbox.py"),
                                                              encoding="utf-8").read(), re.M).group(1)).values())
check("C3 ...and it outlasts every wait of the suite, so a child that should have died is still seen alive",
      isinstance(spin_s, (int, float)) and spin_s > outer, (spin_s, outer))

# ------------------------------------------------------------------ D. timings
best_try, _tries = source_of("test_a14_boot_probe.py", "best_try", "TRIES")


def series(*seconds):
    left = list(seconds)
    return lambda: {"dt": left.pop(0)}, left


if best_try:
    f, left = series(3.94, 0.55, 9.0)
    r = best_try(f, 1.0)
    check("D1 one stall of the machine is not the speed of the code; it stops at the first good attempt",
          r["dt"] == 0.55 and left == [9.0] and "3.94" in r["took"], (r, left))
    f, left = series(4.0, 4.1, 4.2, 0.1)
    r = best_try(f, 1.0)
    check("D2 a fault that costs its time in every attempt stays a failure after three", r["dt"] == 4.0 and left == [0.1], r)
    f, left = series(0.55, 9.0)
    r = best_try(f, 1.0)
    check("D3 a good first attempt is the only one, and reads as it always did", left == [9.0] and r["took"] == "0.55 s", r)
else:
    check("D1 the boot timings are judged by more than one sample", False, "test_a14_boot_probe.py has no best_try")

# ------------------------------------------------------------------ E. the Windows lane's name for its failure
yml = open(os.path.join(HERE, ".github", "workflows", "covenant.yml"), encoding="utf-8").read() if os.path.isfile(
    os.path.join(HERE, ".github", "workflows", "covenant.yml")) else None
if yml is None:
    print("  not run E: the staged copy has no .github; the checkout's own run reads it")
else:
    steps = re.findall(r"- name: Name the failure where it can be read without a login\n(.*?)(?=\n      - name:)", yml, re.S)
    plain = [re.sub(r"\s+", " ", re.search(r"SUMMARY=\$\((.*?)\| awk", x, re.S).group(1).replace("| tr -d '\\r'", "")
                    .replace("ONE_RUN_win.txt", "F").replace("ONE_RUN_ci.txt", "F")).strip() for x in steps]
    check("E1 both lanes name their failure, by the same patterns", len(plain) == 2 and plain[0] == plain[1], len(plain))
    bash = shutil.which("bash") if os.name != "nt" else next(
        (b for b in (os.path.join(os.environ.get("ProgramFiles", ""), "Git", "bin", "bash.exe"),) if os.path.exists(b)), None)
    if len(steps) == 2 and bash:
        d = tempfile.mkdtemp(prefix="dl1e_")
        try:
            script = textwrap.dedent(steps[1].split("run: |\n", 1)[1])
            open(os.path.join(d, "s.sh"), "w", encoding="utf-8", newline="\n").write(script)

            def lane(transcript):
                if transcript is not None:
                    open(os.path.join(d, "ONE_RUN_win.txt"), "w", encoding="utf-8", newline="").write(transcript)
                p = subprocess.run([bash, "--noprofile", "--norc", "-eo", "pipefail", "s.sh"], cwd=d, capture_output=True,
                                   text=True, encoding="utf-8", errors="replace", timeout=60, creationflags=NOWIN)
                return p.returncode, p.stdout.strip()
            rc, said = lane(None)
            check("E2 no transcript: it says so", rc == 0 and "no transcript was written" in said, (rc, said))
            rc, said = lane("  1. SWEEP\r\n    test_a14_boot_probe.py    FAIL   20.0s  14/15 passed\r\n        |   [FAIL] P5b /sync-shaped "
                            "call bounded < 2 x timeout  -- 2.52 s\r\n    suites not clean    1  -> test_a14_boot_probe.py\r\n"
                            "RESULT: FAIL. Something is wrong and it is named above.\r\n")
            check("E3 a red run names the suite and the check, as GitHub runs the step (bash -eo pipefail)",
                  rc == 0 and said.startswith("::error title=") and "test_a14_boot_probe.py" in said and "P5b" in said
                  and "RESULT: FAIL" in said and "\r" not in said, (rc, said))
        finally:
            shutil.rmtree(d, ignore_errors=True)
    elif len(steps) == 2:
        print("  not run E2, E3: no bash on this machine")

# -- F. the check before a push (tools/prepush_linux.py): the time a selection gets, as the real function hands it over
sys.path.insert(0, os.path.join(HERE, "tools"))
import prepush_linux as P                                                       # noqa: E402
d = tempfile.mkdtemp(prefix="dl1f_")
try:
    repo, given = os.path.join(d, "repo"), []
    os.makedirs(repo)
    for n, body in (("covenant_one.py", 'SUITES = [("test_x.py", 60, "STUB")]\nIN_PLACE = []\n'), ("test_x.py", "print(1)\n")):
        open(os.path.join(repo, n), "w", encoding="utf-8").write(body)
    clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    for a in (["init", "-q"], ["add", "-A"], ["-c", "user.name=dl1", "-c", "user.email=dl1@localhost", "commit", "-q", "-m", "one"]):
        subprocess.run(["git"] + a, cwd=repo, env=clean, check=True, capture_output=True, creationflags=NOWIN)
    sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, env=clean, check=True, capture_output=True, text=True,
                         encoding="utf-8", creationflags=NOWIN).stdout.strip()
    real, P._run_bounded = P._run_bounded, lambda cmd, cwd, env, limit: given.append(limit)     # None: it did not finish
    try:
        res = P.linux_run(repo, sha, "side", "selected", ["test_x.py"], state=os.path.join(d, "state"), say=lambda *_a: None)
    finally:
        P._run_bounded = real
    check("F1 a selection, which can hold nearly every suite, may take as long as the whole sweep",
          len(given) == 1 and given[0] >= P.TIMEOUT["full"], (given, P.TIMEOUT, res.get("reason")))
    check("F2 ...and one that still does not finish is not run, neither red nor a pass",
          res.get("status") == "not_run" and res.get("red") == [] and "UNMEASURED" in res.get("reason", ""), res)
finally:
    P._rmtree(d)            # git's files are read-only, which Windows refuses to delete. Never a chmod over the whole folder:
    #                         on Linux it holds a link to the system's own python, and chmod follows links.
check("F3 ...and this suite leaves no folder of its own behind", not os.path.exists(d), d)

print("\nDL1: %d/%d passed" % (sum(ok), len(ok)))
sys.exit(0 if all(ok) else 1)
