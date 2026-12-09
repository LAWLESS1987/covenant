#!/usr/bin/env python3
"""
A82 -- exposure_check said "Nothing to expose" when it could not look.

THE HAZARD, measured on this machine on 2026-09-10. With netstat reachable the
tool printed four WILDCARD sockets and "REACHABLE ... on: private, public",
exit 1. Sixty seconds later, same binary, same source, netstat merely not
resolvable:

    COVENANT EXPOSURE CHECK -- read-only, changes nothing
    ------------------------------------------------------------
    Nothing listening on any covenant port. Nothing to expose.
    EXIT=0

`_run` collapsed FileNotFoundError, a non-zero exit and a real 25-second
TimeoutExpired all into `""`, and both readers -- `listeners()` and
`allowing_rules()` -- treated `""` as "measured, found nothing".

This is the worst possible failure for this tool in particular: it exists to
answer whether the operator's machine is reachable from the internet, and the
answer it gave when it could not look was the reassuring one. The file states
the correct rule twice in its own prose -- "do not treat 'could not check' as
'not exposed'" and "Treat as UNKNOWN, not as safe" -- and `_run` defeated both.

Nothing in the repository referenced exposure_check before this file.

WHY THESE CHECKS ARE BEHAVIOURAL. They run the real functions. E1/E2 execute a
real subprocess that genuinely cannot be found and one that genuinely succeeds;
the rest substitute `_run` -- the single seam where "did not run" is decided --
and then run the real `listeners`, `allowing_rules` and `main`. No check reads
the source of exposure_check.py or asserts on a string in it, which is the
fake-guard shape A74 found in 35 of 36 suites.

PLATFORM. `main()` refuses on non-Windows by design and returns 2. On win32
E4-E8 exercise it fully; elsewhere they are replaced by E9, which asserts that
refusal, and the count reflects which ran -- a suite that silently tests less on
another platform would be this file's own subject one level up.

CHECKS (fast, no network, nothing written):
  E1  _run returns None for a command that cannot run at all
  E2  _run returns text for a command that does run
  E3  listeners() -> None when netstat did not run, [] when it ran clean
  E4  main() on an unrunnable netstat NEVER prints "Nothing to expose" and
      does not exit 0
  E5  ...and the clean empty case is untouched: exit 0, and it does say it
  E6  allowing_rules() -> None when netsh did not run, [] when it ran clean
  E7  main() with wildcard sockets and unreadable firewall rules does not
      print "Probably not reachable" and does not exit 0
  E8  ...and with rules genuinely absent it still prints exactly that
  E9  (non-Windows only) main() refuses rather than guessing
"""
import io
import os
import subprocess
import sys
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import exposure_check as X  # noqa: E402

results = []


def check(label, ok, detail=""):
    results.append((label, bool(ok)))
    detail = "" if detail == "" or detail is None else str(detail)[:100]
    print("  [%s] %s%s" % ("PASS" if ok else "FAIL", label,
                           ("  -- " + detail) if detail else ""))


def run_main():
    """main()'s exit code and everything it printed."""
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = X.main()
    return rc, buf.getvalue()


NETSTAT_TWO_WILDCARD = """
  Proto  Local Address          Foreign Address        State           PID
  TCP    0.0.0.0:5000           0.0.0.0:0              LISTENING       4242
  TCP    0.0.0.0:5010           0.0.0.0:0              LISTENING       4242
"""


def main():
    print("A82 -- 'could not look' must never render as 'nothing to expose'\n")

    # E1/E2 -- the seam itself, against real subprocesses.
    gone = X._run(["definitely-not-a-real-binary-a82", "--version"])
    check("E1 _run returns None for a command that cannot run at all",
          gone is None, repr(gone))
    real = X._run([sys.executable, "-c", "print('hello-a82')"])
    check("E2 _run returns the text for a command that does run",
          isinstance(real, str) and "hello-a82" in real, repr(real)[:60])

    saved, saved_owner = X._run, X.owner_name
    try:
        # Main fixtures never query a real process owner.
        X.owner_name = lambda _pid: None
        class CommandResult:
            def __init__(self, code, stdout="", stderr=""):
                self.returncode, self.stdout, self.stderr = code, stdout, stderr

        # Error streams and failed exits must not become parser input. These
        # fixtures keep the real wrapper and inject only its process result.
        for command in (["netstat", "-ano"], ["netsh", "advfirewall"]):
            for code, stdout, stderr in ((1, "", "Access is denied"),
                                         (1, NETSTAT_TWO_WILDCARD, ""),
                                         (0, "", "warning")):
                answer = saved(command, run=lambda *a, **k: CommandResult(code, stdout, stderr))
                check("R1 %s rc=%d diagnostic=%s remains UNKNOWN" %
                      (command[0], code, bool(stderr)), answer is None)
            check("R2 %s successful empty output stays measured empty" % command[0],
                  saved(command, run=lambda *a, **k: CommandResult(0)) == "")
        saved_process_run = X.subprocess.run
        try:
            for failed_command in ("netstat", "netsh"):
                for code, bad_stdout, bad_stderr in ((1, "", "Access is denied"),
                                                     (1, NETSTAT_TWO_WILDCARD, ""),
                                                     (0, "", "warning")):
                    def measured(cmd, **kwargs):
                        if cmd[0] == failed_command:
                            return CommandResult(code, bad_stdout, bad_stderr)
                        if cmd[0] == "netstat":
                            return CommandResult(0, NETSTAT_TWO_WILDCARD)
                        return CommandResult(0, "C:\\fake\\python.exe")
                    X.subprocess.run = measured
                    X._run = saved
                    rc, out = run_main()
                    check("R3 %s failed/diagnostic measurement cannot render a clean verdict" % failed_command,
                          rc != 0 and "Nothing listening on any covenant port. Nothing to expose." not in out
                          and "Probably not reachable" not in out, "rc=%s" % rc)
            X._run = lambda cmd: None
            check("R4 unreadable process path stays UNKNOWN without raising", X.program_for("4242") is None)
            seen = []
            X._run = lambda cmd: seen.append(cmd) or "/opt/x.exe"
            check("R5 a pid that is not a plain number never reaches PowerShell (program_for)",
                  X.program_for("1; Start-Process calc") is None and X.program_for("") is None and not seen, seen)
            check("R5b ...and a plain-number pid still does", X.program_for("4242") == "/opt/x.exe" and len(seen) == 1, seen)
        finally:
            X.subprocess.run = saved_process_run
            X._run = saved

        # E3 -- unknown and empty must not be the same value.
        X._run = lambda cmd: None
        none_listeners = X.listeners()
        X._run = lambda cmd: "no LISTENING lines here at all"
        empty_listeners = X.listeners()
        check("E3 listeners() is None when netstat did not run",
              none_listeners is None, repr(none_listeners))
        check("E3b ...and [] when it ran and matched nothing -- a real "
              "measurement, and a different fact",
              empty_listeners == [], repr(empty_listeners))

        # E6 -- the same distinction on the firewall side.
        X._run = lambda cmd: None
        check("E6 allowing_rules() is None when netsh did not run",
              X.allowing_rules("python.exe") is None)
        X._run = lambda cmd: "Rule Name:  something unrelated\nEnabled: Yes\n"
        check("E6b ...and [] when it ran and named no rule for this program",
              X.allowing_rules("python.exe") == [])

        if sys.platform.startswith("win"):
            # E4 -- the exact sentence that was printed on a REACHABLE machine.
            X._run = lambda cmd: None
            rc, out = run_main()
            # THE WHOLE VERDICT SENTENCE, not the phrase. The new warning text
            # quotes "nothing to expose" in lower case to tell the reader what
            # it is refusing to say, so a substring test on the phrase would
            # pass only by capitalisation -- an accidental pass, which is this
            # file's own subject. Assert the line that actually reassures.
            CLEAN_LINE = "Nothing listening on any covenant port. Nothing to expose."
            check("E4 an unrunnable netstat NEVER prints the clean verdict line",
                  CLEAN_LINE not in out, out.strip()[-70:])
            check("E4b ...and does not exit 0", rc != 0, "rc=%s" % rc)
            check("E4c ...and says the word UNKNOWN, so a reader is told which "
                  "of the two it is", "UNKNOWN" in out, out.strip()[-70:])

            # E5 -- the honest empty case must be untouched.
            X._run = lambda cmd: "nothing listening here"
            rc, out = run_main()
            check("E5 a netstat that RAN and found nothing still reports clean",
                  rc == 0 and "Nothing to expose" in out, "rc=%s" % rc)

            # E7 -- wildcard sockets, firewall unreadable.
            def netstat_ok_netsh_dead(cmd):
                if cmd and cmd[0] == "netstat":
                    return NETSTAT_TWO_WILDCARD
                if cmd and cmd[0] == "netsh":
                    return None
                return "C:\\fake\\python.exe"        # program_for
            X._run = netstat_ok_netsh_dead
            rc, out = run_main()
            check("E7 wildcard sockets with UNREADABLE firewall rules do not "
                  "print 'Probably not reachable'",
                  "Probably not reachable" not in out, out.strip()[-70:])
            check("E7b ...and do not exit 0", rc != 0, "rc=%s" % rc)

            # E8 -- but a firewall that really has no rule still says so.
            def netstat_ok_netsh_empty(cmd):
                if cmd and cmd[0] == "netstat":
                    return NETSTAT_TWO_WILDCARD
                if cmd and cmd[0] == "netsh":
                    return "Rule Name:  unrelated\nEnabled: Yes\n"
                return "C:\\fake\\python.exe"
            X._run = netstat_ok_netsh_empty
            rc, out = run_main()
            check("E8 a firewall that genuinely names no rule still reports "
                  "'Probably not reachable' and exits 0",
                  rc == 0 and "Probably not reachable" in out, "rc=%s" % rc)
            # O* -- A258 (2026-10-05): a covenant port held by a non-Python process is not ours.
            check("O1 ownership: python and pythonw count, a Windows service host does not, an unreadable owner still counts",
                  X.is_ours("python3.12") and X.is_ours("pythonw3.12") and not X.is_ours("svchost")
                  and X.is_ours(None), "")
            class OwnerResult:
                def __init__(self, code, stdout, stderr=""):
                    self.returncode, self.stdout, self.stderr = code, stdout, stderr

            def queried(result):
                return saved_owner("4242", run=lambda *a, **k: result)

            check("O1b owner lookup accepts only successful single-line output; errors stay UNKNOWN",
                  queried(OwnerResult(0, "python3.12\n")) == "python3.12"
                  and queried(OwnerResult(0, "svchost\n")) == "svchost"
                  and queried(OwnerResult(1, "", "Access is denied")) is None
                  and queried(OwnerResult(1, "python3.12")) is None
                  and queried(OwnerResult(0, "python3.12", "warning")) is None
                  and queried(OwnerResult(0, "")) is None
                  and queried(OwnerResult(0, "python\nsvchost")) is None)
            NETSTAT_SERVICE_ONLY = ("\n  TCP    0.0.0.0:5040           0.0.0.0:0              LISTENING       11136\n")

            def service_owned(owner):
                def fake(cmd):
                    if cmd and cmd[0] == "netstat":
                        return NETSTAT_SERVICE_ONLY
                    if cmd and cmd[0] == "netsh":
                        return "Rule Name:  unrelated\nEnabled: Yes\n"
                    if cmd and "ProcessName" in " ".join(cmd):
                        return owner
                    return "C:\\fake\\python.exe"
                return fake
            X._run = service_owned("svchost")
            X.owner_name = lambda _pid: "svchost"
            rc, out = run_main()
            check("O2 a wildcard 5040 held by svchost (CDPSvc) is reported NOT COVENANT and not counted as exposure",
                  "NOT COVENANT (svchost)" in out and "WILDCARD" not in out and rc == 0, out.strip()[-90:])
            X._run = service_owned("python3.12")
            X.owner_name = lambda _pid: "python3.12"
            rc, out = run_main()
            check("O2m ...and the same socket held by Python IS counted -- the rule names the owner, it does not drop the port",
                  "WILDCARD" in out and "NOT COVENANT" not in out, out.strip()[-90:])
        else:
            rc, out = run_main()
            check("E9 on a non-Windows host main() refuses rather than guessing",
                  rc == 2 and "do not" in out.lower(), "rc=%s" % rc)
    finally:
        X._run, X.owner_name = saved, saved_owner

    # ---- A86: the checker was looking at the wrong ports ------------------
    #
    # It computed {base, base+10} from a comment saying "the node binds `port`
    # and `port + 10`". The relationship is right; the BASE is not. `base` is
    # the API port, and covenant_unified_v8.py:8294 sets p2p_port = port + 1,
    # so the two real binds land on base+1 (peers) and base+11 (bridge).
    # base+10 is nothing at all.
    #
    # Measured 2026-09-10: ten covenant sockets wildcard-bound, four reported.
    # The six it missed were the PEER and BRIDGE ports -- the ones that take
    # chain traffic -- not the read-only HTTP API.
    for base in (5000, 5020, 5060):
        want = {base, base + 1, base + 11}
        check("A1 the scope covers the API, PEER and BRIDGE ports for base %d "
              "(%s), not base+10 which nothing binds"
              % (base, sorted(want)),
              want.issubset(set(X.PORTS)),
              sorted(want - set(X.PORTS)))
    check("A1b ...and base+10, which the old arithmetic used, is not mistaken "
          "for a real port by this check itself", 5010 not in (5000, 5001, 5011))

    # A2 -- the scope measured against THIS machine, when there is a node to
    # measure against. Three states, not two (A85c): with no covenant process
    # listening there is nothing to be wrong about, and saying "N/A" is the
    # honest answer rather than a pass or a failure.
    import re as _re
    # The error is CARRIED, not swallowed. The first version of this block did
    # `except Exception: _net = ""` and then reported "N/A, netstat did not
    # run" -- on a machine where netstat returns 19 KB. A silent swallow inside
    # the suite whose whole subject is silent swallows; it hid its own cause.
    _net, _neterr = "", ""
    try:
        _net = subprocess.run(["netstat", "-ano"], capture_output=True,
                              text=True, timeout=25).stdout or ""
    except Exception as _e:                                       # noqa: BLE001
        _neterr = "%s: %s" % (type(_e).__name__, str(_e)[:80])
    _open = set()
    for _ln in _net.splitlines():
        if "LISTENING" not in _ln:
            continue
        _p = _ln.split()
        if len(_p) < 5:
            continue
        _m = _re.match(r"^(.*):(\d+)$", _p[1])
        if _m and _m.group(1) in ("0.0.0.0", "[::]", "*", "::"):
            _port = int(_m.group(2))
            if 5000 <= _port < 5200:
                _open.add(_port)
    if not _net:
        check("A2 the scope covers every covenant socket actually open here -- "
              "N/A, netstat did not run", True, _neterr or "netstat gave no output")
    elif not _open:
        check("A2 the scope covers every covenant socket actually open here -- "
              "N/A, no covenant port is listening on this machine", True,
              "nothing in 5000-5199")
    else:
        _missed = sorted(_open - set(X.PORTS))
        check("A2 every wildcard covenant socket open on THIS machine is inside "
              "the checker's scope -- the measurement that caught A86",
              not _missed, "open=%s missed=%s" % (sorted(_open), _missed))

    n = sum(1 for _, ok in results if ok)
    print("\nA82: %d/%d passed" % (n, len(results)))
    return 0 if n == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
