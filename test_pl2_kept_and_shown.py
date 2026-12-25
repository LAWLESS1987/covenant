#!/usr/bin/env python3
"""test_pl2_kept_and_shown.py -- PL2 (2026-12-24): what the laptop's record says about a message is what is true of it.

After A594 a message goes to the phone once. What the record said about it was still too much: "seen" was written when the
app KEPT a message, and was read as "shown", though a batch of 18 put three on the screen. And the two hours between
batches were skipped by about half of the check-ins that confirm one. Temporary files and made-up messages only:

  PL2a  the two hours hold at every fraction of a second (PL1g runs its clock on whole seconds and could not see it)
  PL2b  kept and shown are two marks, and one is never taken for the other
  PL2c  --list tells the cases apart, and says "not known" where the app never told
  PL2d  a note that something stands still until he acts says so (kind="approval"). The app rings for a question or an approval
        only, so without the word these would come without a sound, the succession notice among them. The same words ring once a day
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import types

TMP = tempfile.mkdtemp(prefix="pl2_")
os.environ["COVENANT_CONTACT_OUTBOX"] = os.path.join(TMP, "default_outbox.jsonl")
os.environ["COVENANT_CONTACT_STATE"] = os.path.join(TMP, "default_state.json")
os.environ["COVENANT_CONTACT_REFUSED"] = os.path.join(TMP, "default_refused.jsonl")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import covenant_contact as CT   # noqa: E402

NOW = 1_800_000_000.0
FAILURES, PASSED = [], [0]


def check(label, ok, detail=""):
    print("  %-74s %s%s" % (label, "OK" if ok else "*** FAIL ***", ("  " + str(detail)[:300]) if detail and not ok else ""))
    if ok:
        PASSED[0] += 1
    else:
        FAILURES.append(label)


def place(rows):
    d = tempfile.mkdtemp(prefix="line_", dir=TMP)
    ob = os.path.join(d, "outbox.jsonl")
    with open(ob, "w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    return ob, os.path.join(d, "state.json")


def row(n, at, kind="message"):
    return {"id": "%s%08d" % (kind[0], n), "t": "t", "at": at, "actor": "x", "why": "w", "text": "made up %d" % n, "kind": kind}


def checkin(ob, st, at, kept=(), shown=None):
    body = {"contact_seen": list(kept)}
    if shown is not None:
        body["contact_shown"] = list(shown)
    return CT.checkin_fields(body, state_path=st, outbox=ob, now=at).get("messages", [])


def pl2a():
    print("PL2a -- two hours, at every fraction of a second")
    batches = []
    for part in (0.00, 0.06, 0.09, 0.51):
        t = NOW + part
        ob, st = place([row(k, t + 600 * k) for k in range(72)])
        rows, kept, came = CT._rows(ob), [], 0
        for k in range(72):                                       # half a day of check-ins; what is not written yet is not there
            with open(ob, "w", encoding="utf-8", newline="\n") as fh:
                fh.writelines(json.dumps(r) + "\n" for r in rows[:k + 1])
            got = checkin(ob, st, t + 600 * k, kept[-200:])
            kept += [m["id"] for m in got]
            came += bool(got)
        batches.append(came)
    check("PL2a 72 messages in half a day come in 6 batches whatever the clock's fraction", set(batches) == {6}, batches)
    ob, st = place([row(1, NOW)])
    checkin(ob, st, NOW + 0.06, ["m00000001"])
    seen = CT._state(st)["seen"]
    check("PL2a a clock set back an hour still does not hold the line shut", not CT._on_hold(CT._rows(ob), {"seen": seen}, NOW - 3600))


def pl2b():
    print("PL2b -- kept is not shown")
    ob, st = place([row(i, NOW) for i in range(18)])
    ids = ["m%08d" % i for i in range(18)]
    checkin(ob, st, NOW)
    checkin(ob, st, NOW + 600, ids, ids[-3:])
    s = CT._state(st)
    check("PL2b a batch of 18 of which three were on the screen: 18 kept, 3 shown",
          len(s.get("seen") or {}) == 18 and sorted(s.get("shown") or {}) == ids[-3:], {k: len(v) for k, v in s.items() if isinstance(v, dict)})
    checkin(ob, st, NOW + 1200, ids, ids)
    s = CT._state(st)
    check("PL2b the rest are marked when they are shown, and the first time stands",
          len(s.get("shown") or {}) == 18 and (s.get("shown") or {}).get(ids[-1]) == NOW + 600 and (s.get("shown") or {}).get(ids[0]) == NOW + 1200)
    ob, st = place([row(1, NOW), row(2, NOW)])
    got = checkin(ob, st, NOW, (), ["m00000001"])
    check("PL2b a shown mark alone does not take a message off the line", [m["id"] for m in got] == ["m00000001", "m00000002"], got)
    ob, st = place([row(1, NOW)])
    checkin(ob, st, NOW, ["m00000001"])
    check("PL2b an app that does not send the new mark leaves no claim about the screen", not CT._state(st).get("shown"))
    for odd in ("m00000001", {"m00000001": 1}, None, [None, 7, {"a": 1}]):   # whatever a body holds, the check-in answers
        ob, st = place([row(1, NOW)])
        got = CT.checkin_fields({"contact_seen": [], "contact_shown": odd}, state_path=st, outbox=ob, now=NOW).get("messages", [])
        if [m["id"] for m in got] != ["m00000001"]:
            break
    check("PL2b a mark in a form nobody expects does not stop the line", [m["id"] for m in got] == ["m00000001"], (odd, got))


def listed(ob, st, n):
    env = dict(os.environ, COVENANT_CONTACT_OUTBOX=ob, COVENANT_CONTACT_STATE=st, PYTHONIOENCODING="utf-8")
    out = subprocess.run([sys.executable, "-B", os.path.join(HERE, "covenant_contact.py"), "--list", str(n)], env=env, capture_output=True,
                         text=True, encoding="utf-8", timeout=60).stdout.splitlines()
    return {ln.split()[1]: ln.split(" | ", 1)[1] for ln in out if " | " in ln}


def pl2c():
    print("PL2c -- the list")
    ob, st = place([row(i, NOW) for i in range(4)] + [dict(row(4, NOW, "summary"), covers=["m00000003"])])
    checkin(ob, st, NOW)
    checkin(ob, st, NOW + 600, ["m00000000", "m00000001"], ["m00000000"])
    say = listed(ob, st, 5)
    check("PL2c shown in his open chat", say.get("m00000000", "").startswith("on the phone yes, shown yes |"), say.get("m00000000"))
    check("PL2c kept by the app and not shown yet", say.get("m00000001", "").startswith("on the phone yes, shown not yet |"), say.get("m00000001"))
    check("PL2c not confirmed by the phone", say.get("m00000002", "").startswith("on the phone no |"), say.get("m00000002"))
    check("PL2c covered by a summary", say.get("m00000003", "").startswith("on the phone no, covered by summary s00000004 |"), say.get("m00000003"))
    ob, st = place([row(1, NOW)])
    checkin(ob, st, NOW, ["m00000001"])
    say = listed(ob, st, 1)
    check("PL2c kept by an app that does not tell the two apart: not known, never not yet",
          say.get("m00000001", "").startswith("on the phone yes, shown not known"), say.get("m00000001"))


def pl2d():
    print("PL2d -- what waits for him says so")
    import covenant_earn as E
    import covenant_succession as SU
    d = tempfile.mkdtemp(prefix="senders_", dir=TMP)

    class Started(Exception):
        pass

    def no_server(*_a, **_k):                                     # serve() tells him before it opens a port, and ends here
        raise Started

    def offers(name, state):
        """The real start of the sales service with a made-up gate; no port, no thread, no network."""
        gate = types.SimpleNamespace(decide=lambda text: {"state": state(text), "message": "made up", "judge": "none", "ms": 1})
        app = E.App(gate=gate, facilitator=object(), ledger=os.path.join(d, name + ".jsonl"), grant_path=os.path.join(d, "no_grant.json"),
                    trials_dir=d, sanctions_path=os.path.join(d, "no_list.json"), funnel_path=os.path.join(d, name + "_funnel.json"))
        real, E.ThreadingHTTPServer = E.ThreadingHTTPServer, no_server
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                E.serve(port=0, app=app, block=False)
        except Started:
            pass
        finally:
            E.ThreadingHTTPServer = real
        return app, (CT._rows() or [{}])[-1]

    app, told = offers("held", lambda text: "held")
    check("PL2d an offer the gate holds waits for his word", (told.get("why"), told.get("kind")) == ("earn: the offers need your word", "approval"), told)
    offers("held again", lambda text: "held")
    with open(CT.OUTBOX, encoding="utf-8") as fh:
        rows = [json.loads(ln) for ln in fh]
    with open(CT.OUTBOX, "w", encoding="utf-8", newline="\n") as fh:
        fh.writelines(json.dumps(dict(r, at=r["at"] - 90000)) + "\n" for r in rows)
    offers("held a day later", lambda text: "held")
    kinds = [r.get("kind") for r in CT._rows()]
    check("PL2d a service that starts again and again rings for his word once a day; in between it waits with the rest",
          kinds == ["approval", "message", "approval"], kinds)
    _app, told = offers("refused", lambda text: "violates" if " shape -- " in text and " receipt -- " not in text else "clean")
    check("PL2d an offer the gate refuses does not: his word cannot open it",
          (told.get("why"), told.get("kind")) == ("earn: the offers need your word", "message") and "refusal" in told.get("text", ""), told)
    app._tell_unknown({"offer": "receipt", "amount": "1", "id": "r1", "why": "made up"})
    told = CT._rows()[-1]
    check("PL2d a payment whose outcome is not known waits for him", (told.get("why"), told.get("kind")) == ("earn: a payment needs your look", "approval"), told)
    register = os.path.join(d, "register.json")
    with open(register, "w", encoding="utf-8") as fh:
        json.dump({"successors": [{"name": "A. Example", "channels": {"phone": "none"}}], "activation": {"silent_days": 30}}, fh)
    silent = {k: {"at": 1.0, "hours": 24000.0} for k in ("phone", "chat", "contact", "git")}
    SU.check(NOW, notify=lambda *_a, **_k: {}, say=lambda *_a: None, dry_run=False, path=register, state_path=os.path.join(d, "s.json"),
             letter_path=os.path.join(d, "letter.txt"), signs=silent)
    told = CT._rows()[-1]
    check("PL2d the succession notice asks for his answer", (told.get("why"), told.get("kind")) == ("succession: due", "approval"), told)


def main():
    for part in (pl2a, pl2b, pl2c, pl2d):
        part()
    print("PL2: %d passed, %d failed" % (PASSED[0], len(FAILURES)))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
