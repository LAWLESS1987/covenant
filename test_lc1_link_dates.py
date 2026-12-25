#!/usr/bin/env python3
"""LC1 (2026-12-24): the dates on which the links between the machines end are read, and said in time.

That evening this machine's web certificate had five hours left and 434 of 434 renewals had failed, the keys of the
hosted network had an end nobody here knew of, and nothing in this repository read an end date.
covenant_highway.detect_link_credential_expiring:

  L1  the keys: its owner's machines only, by kind and never by name; an answer that cannot be read is never "well"
  L2  the door: a certificate in force, one that has ended, one that cannot be judged, and no door at all
  L3  the lines: a key at 30 days, a certificate at a sixth of its life, driven both ways, and the words he reads
  L4  not read is "unknown"; a date that was read goes on counting when later readings fail; an old one is let go
  L5  two visits to the door a day, and none at all while the visit cannot be written down
  L6  a damaged note and a clock that was set back heal by themselves; a full disk does not cost the note
  L7  no name and no address in the reading, the note or the alert, and his line does not refuse the alert
  L8  on the road: registered, no remedy, a complete card; one message when it begins and one when it ends

A stand-in clock, client and door (one handshake is real, with a door of this suite's own on the loopback). Nothing real
is asked and nothing live is written.
Run:  python test_lc1_link_dates.py
"""
import builtins
import io
import json
import os
import shutil
import socket
import ssl
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
TMP = tempfile.mkdtemp(prefix="lc1_")
os.environ["COVENANT_HIGHWAY_LAST_SENSE"] = os.path.join(TMP, "last_sense.json")     # a round writes here, not in ops/
import covenant_highway as H  # noqa: E402

NAME = "link_credential_expiring"
NOW = 1_900_000_000.0
DAY = 86400.0
KEY, CERT = "the hosted network's key of ", "this machine's web certificate"
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append(bool(ok))
    print(("  ok    " if ok else "  FAIL  ") + name + ("" if ok or detail == "" else "  -- %s" % (detail,)), flush=True)


def raised(fn):
    try:
        return "no error: %r" % (fn(),)
    except Exception as e:                                       # noqa: BLE001
        return type(e).__name__


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def client(status, doors=None):
    """Stands in for the network client's command line: the answer to `status`, and to `serve status`. bytes: said as they are."""
    class Out:
        def __init__(self, d):
            self.stdout = d if isinstance(d, bytes) else json.dumps(d).encode("utf-8")
    return lambda argv, **kw: Out(({} if doors is None else doors) if argv[1] == "serve" else status)


def machine(os_name, days, user=7, name="secret-name"):
    return {"UserID": user, "OS": os_name, "HostName": name, "DNSName": name + ".example.test.",
            "TailscaleIPs": ["192.0.2.7"], **({"KeyExpiry": iso(NOW + days * DAY)} if days is not None else {})}


STATUS = {"BackendState": "Running", "Self": machine("windows", 78),
          "Peer": {"a": machine("android", 29), "b": machine("linux", 154), "c": machine("windows", -1, user=8),
                   "d": machine("linux", None)}}
DOORS = {"Web": {"secret-name.example.test:8443": {}, "secret-name.example.test:443": {}}}
FAR = [["a far key", NOW + 300 * DAY, 30 * DAY]]
_n = [0]


def note():
    _n[0] += 1
    return os.path.join(TMP, "note%d.json" % _n[0])


def look(keys=FAR, door=(), now=NOW, cache=None):
    """One reading with what the two readers would give; a reader that is an exception raises it."""
    def reader(v):
        def read():
            if isinstance(v, Exception):
                raise v
            return [list(r) for r in v]
        return read
    return H.detect_link_credential_expiring(keys=reader(keys), door=reader(door), now=now, cache=cache or note())


def l1():
    print("L1 -- the keys of the hosted network")
    rows = H._link_keys(run=client(STATUS))
    check("this machine, the phone and another machine of its owner; not a guest's, not one without an end",
          sorted(r[0] for r in rows) == [KEY + "another machine (linux)", KEY + "the phone", KEY + "this machine"], rows)
    check("each with its own end, and 30 days to say so",
          {r[0]: round((r[1] - NOW) / DAY) for r in rows} == {
              KEY + "this machine": 78, KEY + "the phone": 29, KEY + "another machine (linux)": 154}
          and {r[2] for r in rows} == {30 * DAY}, rows)
    out = {"BackendState": "NeedsLogin", "Self": {"UserID": 0, "OS": "windows"}}
    check("a client that is signed out is an error, not a list without ends", raised(lambda: H._link_keys(run=client(out)))
          == "ValueError")
    odd = dict(STATUS, Self=dict(STATUS["Self"], KeyExpiry="next spring"))
    check("an end that cannot be read is an error, not a key without an end",
          raised(lambda: H._link_keys(run=client(odd))) == "ValueError")


def l2():
    print("\nL2 -- this machine's web door")
    seen = []

    def visit(answer):
        def go(*where):
            seen.append(where)
            if isinstance(answer, Exception):
                raise answer
            return answer
        return go

    def refused(code):
        e = ssl.SSLCertVerificationError("stand-in")
        e.verify_code = code
        return e
    cert = {"notBefore": "Mar  1 00:00:00 2030 GMT", "notAfter": "May 30 00:00:00 2030 GMT"}
    run = client(STATUS, DOORS)
    rows = H._link_door(run=run, visit=visit(cert))
    check("one visit, to one door, under the name a visitor uses",
          seen == [("192.0.2.7", 443, "secret-name.example.test")], seen)
    check("a certificate of 90 days: its end, and 15 days to say so",
          [r[0] for r in rows] == [CERT] and iso(rows[0][1]) == "2030-05-30T00:00:00Z"
          and round(rows[0][2]) == 15 * DAY, rows)
    check("one that has ended is a reading (what every visitor gets), not an error",
          H._link_door(run=run, visit=visit(refused(10))) == [[CERT, None, 0]])
    check("one that cannot be judged (a wrong name) is an error, not 'ended'",
          raised(lambda: H._link_door(run=run, visit=visit(refused(62)))) == "SSLCertVerificationError")

    def handshake(alert):
        """A real one, on this machine's loopback, with a door that has no certificate to show and says so with `alert`."""
        door = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        door.sni_callback = lambda *_a: alert

        def answer(srv):
            try:
                door.wrap_socket(srv.accept()[0], server_side=True)
            except OSError:
                pass
        with socket.create_server(("127.0.0.1", 0)) as srv:
            threading.Thread(target=answer, args=(srv,), daemon=True).start()
            here = client({"Self": {"TailscaleIPs": ["127.0.0.1"]}}, {"Web": {"a.example.test:%d" % srv.getsockname()[1]: {}}})
            try:
                return H._link_door(run=here)
            except Exception as e:                               # noqa: BLE001
                return type(e).__name__
    got = [handshake(a) for a in (ssl.ALERT_DESCRIPTION_INTERNAL_ERROR, ssl.ALERT_DESCRIPTION_UNRECOGNIZED_NAME)]
    check("what this client really answers when its own is over and no new one comes, no certificate at all: ended too; "
          "another refusal is an error", got == [[[CERT, None, 0]], "SSLError"], got)
    del seen[:]
    check("no door here: nothing to visit, nothing to say",
          H._link_door(run=client(STATUS), visit=visit(cert)) == [] and seen == [], seen)
    check("...and the same when the client says null", H._link_door(run=client(STATUS, b"null\n"), visit=visit(cert)) == [] and seen == [], seen)
    c, silent = note(), client(b"", b"")

    def both(run, now):
        return H.detect_link_credential_expiring(keys=lambda: H._link_keys(run=run), now=now, cache=c,
                                                 door=lambda: H._link_door(run=run, visit=visit(cert)))
    start = ssl.cert_time_to_seconds(cert["notBefore"])
    got = [both(client({"Self": {"UserID": 7, "TailscaleIPs": ["192.0.2.7"]}}, DOORS), start + 70 * DAY),
           both(silent, start + 76 * DAY)]
    check("a client that gives no answer (its service is not up): an error, and the end that was read before goes on counting",
          [g["state"] for g in got] == [H.ABSENT, H.PRESENT] and CERT in got[1]["measured"]["why"], got)


def l3():
    print("\nL3 -- the lines, both ways")
    phone = lambda left: [[KEY + "the phone", NOW + left, 30 * DAY]]                               # noqa: E731
    check("a key with 30 days and a minute left: nothing", look(keys=phone(30 * DAY + 60))["state"] == H.ABSENT)
    got = look(keys=phone(30 * DAY - 60))
    check("...with a minute less: said", got["state"] == H.PRESENT
          and got["measured"]["why"] == KEY + "the phone ends in 29 day(s)", got)
    door = lambda left: [[CERT, NOW + left, 15 * DAY]]                                             # noqa: E731
    check("a certificate of 90 days with 15 days and a minute left: nothing",
          look(door=door(15 * DAY + 60))["state"] == H.ABSENT)
    check("...with a minute less: said", look(door=door(15 * DAY - 60))["state"] == H.PRESENT)
    got = look(keys=phone(-DAY) + [[KEY + "this machine", NOW + 5 * DAY, 30 * DAY]], door=[[CERT, None, 0]])
    check("what has ended says so, and all of them are named, the longest gone first",
          got["measured"].get("why") == "; ".join([KEY + "the phone has ended", CERT + " has ended",
                                                   KEY + "this machine ends in 5 day(s)"]), got)
    got = look()
    check("nothing near: the next end is still told, in days",
          got == {"state": H.ABSENT, "measured": {"next_end_in_days": 300}}, got)
    check("no end anywhere (expiry off, no door) is well", look(keys=[])["state"] == H.ABSENT)


def l4():
    print("\nL4 -- what could not be read")
    bad = OSError("could not reach secret-name.example.test")
    got = look(keys=bad, door=bad)
    check("neither read: unknown, with the kind of error only", got["state"] == H.UNKNOWN
          and got["measured"]["not_read"] == {"keys": "OSError", "web door": "OSError"}, got)
    got = look(door=bad)
    check("one of the two not read, the other far off: unknown, never 'well'",
          got["state"] == H.UNKNOWN and list(got["measured"]["not_read"]) == ["web door"], got)
    check("...but an end that is near is said all the same",
          look(keys=[["k", NOW + DAY, 30 * DAY]], door=bad)["state"] == H.PRESENT)
    c = note()
    look(cache=c)
    check("a good reading stands for two days of failed ones",
          look(keys=bad, door=bad, now=NOW + 2 * DAY, cache=c)["state"] == H.ABSENT)
    check("...and not for four", look(keys=bad, door=bad, now=NOW + 4 * DAY, cache=c)["state"] == H.UNKNOWN)
    c = note()
    look(keys=[["k", NOW + 35 * DAY, 30 * DAY]], cache=c)
    states = [look(keys=bad, door=bad, now=NOW + d * DAY, cache=c)["state"] for d in (1, 10, 29, 31)]
    check("a date that was read once is still said when it comes near and nothing can be read any more; let go a month on",
          states == [H.ABSENT, H.PRESENT, H.PRESENT, H.UNKNOWN], states)
    check("a key that ended 29 days ago is said, one that ended 31 days ago was left on purpose",
          [look(keys=[["k", NOW - d * DAY, 30 * DAY]])["state"] for d in (29, 31)] == [H.PRESENT, H.ABSENT])


def l5():
    print("\nL5 -- how often it asks")
    asked = {"keys": 0, "door": 0}

    def reader(which):
        def read():
            asked[which] += 1
            return []
        return read
    c = note()
    for minute in range(1440):
        H.detect_link_credential_expiring(keys=reader("keys"), door=reader("door"), now=NOW + 60 * minute, cache=c)
    check("a day of rounds, one a minute: the client 24 times, the door twice", asked == {"keys": 24, "door": 2}, asked)
    asked.update(keys=0, door=0)
    wall = os.path.join(TMP, "a_file")
    with open(wall, "w", encoding="utf-8") as fh:
        fh.write("x")
    got = [H.detect_link_credential_expiring(keys=reader("keys"), door=reader("door"), now=NOW + 60 * i,
                                             cache=os.path.join(wall, "note.json")) for i in range(30)]
    check("a note that cannot be written (a full disk): no visit in 30 rounds, and it says it does not know",
          asked == {"keys": 0, "door": 0} and {g["state"] for g in got} == {H.UNKNOWN}, (asked, got[-1]))


def l6():
    print("\nL6 -- a damaged note, a clock set back")
    left = []
    for text in ("", "{", "[]", "null", '{"keys": 3}'):
        c = note()
        with open(c, "w", encoding="utf-8") as fh:
            fh.write(text)
        left.append(look(cache=c)["state"])
    check("a damaged note is read as no note: asked again, and well", left == [H.ABSENT] * 5, left)
    c = note()
    look(cache=c)
    got = look(now=NOW - 10 * DAY, cache=c)
    check("a clock set back ten days: asked again, not silent for ten days", got["state"] == H.ABSENT, got)
    c = note()
    look(keys=[["k", NOW + DAY, 30 * DAY]], cache=c)

    class Full(io.StringIO):
        """What a full disk does: the file opens, and the words do not go in."""
        def write(self, _text):
            raise OSError(28, "No space left on device")

    def full(file, mode="r", *a, **k):
        if "w" not in mode:
            return real(file, mode, *a, **k)
        real(file, mode, *a, **k).close()
        return Full()
    real, real_fd = builtins.open, os.fdopen
    builtins.open, os.fdopen = full, full
    try:
        got = [look(keys=OSError("x"), door=OSError("x"), now=NOW + 7200 + i, cache=c)["state"] for i in range(3)]
    finally:
        builtins.open, os.fdopen = real, real_fd
    check("a full disk: what was read before is not lost, and is still said", got == [H.PRESENT] * 3, got)


def l7():
    print("\nL7 -- no name, no address")
    c = note()

    def visit(*where):
        e = ssl.SSLCertVerificationError("secret-name.example.test at 192.0.2.7")
        e.verify_code = 10
        raise e
    run = client(STATUS, DOORS)
    got = H.detect_link_credential_expiring(keys=lambda: H._link_keys(run=run),
                                            door=lambda: H._link_door(run=run, visit=visit), now=NOW, cache=c)
    look(keys=OSError("secret-name"), door=OSError("192.0.2.7"), cache=c, now=NOW + DAY)
    with open(c, encoding="utf-8") as fh:
        kept = fh.read()
    check("the real readers on a client's answer full of names: said, and none of them in the reading or the note",
          got["state"] == H.PRESENT and "the phone" in got["measured"]["why"] and "OSError" in kept
          and not any(s in json.dumps(got) + kept for s in ("secret", "example.test", "192.0.2")), (got, kept))
    import covenant_contact as C
    check("his line does not refuse the words", C._screen.search(C.REFUSED, json.dumps(got)) is None)


def l8():
    print("\nL8 -- on the road")
    check("registered, and nothing repairs it by itself", H.DETECTORS.get(NAME) is H.detect_link_credential_expiring
          and not [n for n, r in H.REMEDIES.items() if NAME in (r.get("for") or [])])
    import covenant_fixplan as FP
    check("it has a complete card: what to do, what it gives and what it costs",
          FP.missing(H) == [] and NAME in FP.FIX, FP.missing(H))
    ignore = os.path.join(HERE, ".gitignore")
    if os.path.exists(ignore):
        with open(ignore, encoding="utf-8") as fh:
            check("the note stays out of the public repository", "ops/link_dates.json" in fh.read().split())
    else:
        print("        (no .gitignore beside this copy: not measured here)")
    import covenant_pause
    import covenant_watchdog as W
    end, clock, c = [NOW + DAY], [NOW], note()
    kept, paused = H.DETECTORS, covenant_pause.paused
    H.DETECTORS = {NAME: lambda health=None: H.detect_link_credential_expiring(
        keys=lambda: [[KEY + "the phone", end[0], 30 * DAY]], door=lambda: [], now=clock[0], cache=c)}
    covenant_pause.paused = lambda *a, **k: (False, "")
    gate, said = W.PushGate(), []
    try:
        for minute in range(240):
            if minute == 100:
                end[0] = NOW + 180 * DAY                         # he renewed it
            clock[0] = NOW + 60 * minute
            alerts, _infos = H.run_once(dry_run=True, ledger=os.path.join(TMP, "ledger.jsonl"), health={})
            said += [(minute, m) for m in gate.observe([a for a in alerts if NAME in a])]
    finally:
        H.DETECTORS, covenant_pause.paused = kept, paused
    check("four hours of real rounds, renewed on the way: one message when it begins, one when it ends",
          len(said) == 2 and said[0][1].startswith("ALERT started: highway: " + NAME)
          and "the phone ends in 0 day(s)" in said[0][1]
          and said[1][1] == "CLEARED: highway: " + NAME and 100 < said[1][0] <= 125, said)


def main():
    try:
        for part in (l1, l2, l3, l4, l5, l6, l7, l8):
            part()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    bad = RESULTS.count(False)
    print("\nLC1: %d of %d checks pass" % (len(RESULTS) - bad, len(RESULTS)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
