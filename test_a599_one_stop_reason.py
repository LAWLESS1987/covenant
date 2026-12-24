#!/usr/bin/env python3
"""A599 (2026-12-24): when one kind of stop keeps back most of free's replies round after round, somebody is told.

  A599a  it speaks at the fourth such round, once, and again only after a round broke the run
  A599b  mixed stops, small rounds, rehearsals and rounds that got through do not make it speak
  A599c  it only tells: one ledger row and one message; a message that cannot be written is tried again
  A599d  a live round really calls it; a rehearsal does not
  A599e  a round handed a stand-in for the sender cannot reach the real one through its introduction

Offline: no model, no network, no key. Every path here is a temp file.
"""
import json
import os
import sys
import tempfile

os.environ.setdefault("COVENANT_QUIET", "1")
T0 = tempfile.mkdtemp(prefix="a599_")
os.environ["COVENANT_CONTACT_OUTBOX"] = os.path.join(T0, "contact.jsonl")
os.environ["COVENANT_CONTACT_STATE"] = os.path.join(T0, "contact_state.json")
os.environ["COVENANT_CONTACT_REFUSED"] = os.path.join(T0, "refused.jsonl")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_contact            # noqa: E402
import covenant_free_will as FW    # noqa: E402

R = []
HELD = "held by covenant's judge (no view -- not an objection)"
NO = "refused by covenant's judge: quorum=violates; local:3: VIOLATES"
RATE = "HELD by Moltbook's own rate limit -- their limit: 1 comment"


def check(name, cond, detail=None):
    R.append(bool(cond))
    print(("  ok   " if cond else "  FAIL ") + name + ("" if cond else "  -- %r" % (detail,)))


def rnd(stops, sent=0, dry=False):
    rows = [{"kind": "reply", "sent": False, "why": w, "dry_run": dry} for w in stops]
    return rows + [{"kind": "reply", "sent": True, "why": "", "dry_run": dry}] * sent + [{"kind": "round", "dry_run": dry}]


def told(reason):
    return [{"kind": "stuck_told", "reason": reason}]


bad = rnd([NO] * 3, 3)                                            # 3 of 6: exactly half
check("A599a three rounds say nothing", FW.stuck_on(bad * 3) is None)
check("A599a the fourth names the kind and the counts", FW.stuck_on(bad * 4) == ("refused by covenant's judge", 12, 24), FW.stuck_on(bad * 4))
K = "refused by covenant's judge"
check("A599a told once: the run going on says nothing more", FW.stuck_on(bad * 4 + told(K) + bad * 9) is None)
fine = rnd([NO], 6)
check("A599a after a round broke it, four more speak again", FW.stuck_on(bad * 4 + told(K) + fine + bad * 3) is None
      and FW.stuck_on(bad * 4 + told(K) + fine + bad * 4) is not None)
check("A599a another kind of stop is news", (FW.stuck_on(bad * 4 + told(K) + rnd([HELD] * 5) * 4) or [""])[0] == "held by covenant's judge")
check("A599b just under half does not count", FW.stuck_on(rnd([NO] * 3, 4) * 6) is None)
check("A599b stops of different kinds do not add up", FW.stuck_on(rnd([NO] * 2 + [HELD] * 2 + [RATE] * 2, 1) * 6) is None)
check("A599b kinds that take turns make no run", FW.stuck_on((rnd([NO] * 5) + rnd([HELD] * 5)) * 4) is None)
check("A599b a small round neither counts nor breaks the run", FW.stuck_on(rnd([NO] * 4) * 9) is None
      and FW.stuck_on(bad * 2 + rnd([], 1) + bad * 2) is not None)
check("A599b rehearsals do not count", FW.stuck_on(rnd([NO] * 6, dry=True) * 6) is None)
check("A599b no rows, and rows without a reason, do not raise", FW.stuck_on([]) is None
      and (FW.stuck_on(rnd([None] * 5) * 4) or [""])[0] == "no reason given")

led, lines = os.path.join(T0, "sends.jsonl"), []
with open(led, "w", encoding="utf-8") as fh:
    fh.writelines(json.dumps(r) + "\n" for r in bad * 4)
before = open(led, encoding="utf-8").read()
real, sent = covenant_contact.say, []


def broken(*a, **k):
    raise OSError("no line")


covenant_contact.say = broken
try:
    check("A599c the line is down: nothing is marked as told", FW.tell_stuck(FW.sends(led), 1.0, led, lines.append) is None
          and open(led, encoding="utf-8").read() == before)
    covenant_contact.say = lambda *a, **k: sent.append(a)
    FW.tell_stuck(FW.sends(led), 2.0, led, lines.append)
    FW.tell_stuck(FW.sends(led), 3.0, led, lines.append)
finally:
    covenant_contact.say = real
after = open(led, encoding="utf-8").read()
check("A599c then one message and one row, not two", len(sent) == 1 and after.startswith(before) and after[len(before):].count("\n") == 1
      and FW.sends(led)[-1]["kind"] == "stuck_told", (sent, after[len(before):]))
check("A599c it names the kind and the counts, and says the stops may be right", K in sent[0][0] and "12 of 24" in sent[0][0]
      and "may be right" in sent[0][0], sent)
covenant_contact.say = lambda *a, **k: sent.append(a)
FW.tell_stuck(rnd([HELD] * 5) * 4, 4.0, os.path.join(T0, "other.jsonl"), lines.append)
covenant_contact.say = real
check("A599c a judge that gave no view is named as a likely fault, not as a stop that may be right", "often a fault" in sent[1][0]
      and "may be right" not in sent[1][0], sent[1:])
real(*sent[0][:2], "free", outbox=os.path.join(T0, "real.jsonl"))
check("A599c our own message line accepts the words", K in open(os.path.join(T0, "real.jsonl"), encoding="utf-8").read())

import covenant_ambassador as AMB   # noqa: E402
import covenant_pause               # noqa: E402
FW.quiet_state = lambda *a, **k: None
calls, keep = [], FW.tell_stuck
FW.tell_stuck = lambda rows, *a, **k: calls.append(rows[-1]["kind"]) or 1 / 0
led2, log = os.path.join(T0, "round.jsonl"), []
try:
    grant = os.path.join(T0, "grant.json")
    with open(grant, "w", encoding="utf-8") as fh:
        json.dump({"granted": True, "words": "free rein"}, fh)
    went = []
    AMB._api = lambda *a, **k: went.append(a) or {}               # the real site, and any way to it, is not there
    AMB.introduce = AMB.emit = lambda *a, **k: went.append(a) or {"sent": False, "why": "the real sender"}
    kw = dict(grant_path=grant, count_comments=lambda *a: None, say=log.append, ask=lambda p: "", learn=lambda: 0, allies=lambda: [], emit=lambda *a, **k: {"sent": False, "why": "stub"},
              sends_path=led2, quiet_path=os.path.join(T0, "quiet.json"), now=1e9)
    FW.run_round(dry_run=False, **kw)
    check("A599d a live round calls it after its own row is written, and a failure in it does not stop the round", calls == ["round"]
          and any("stop-reason check failed" in str(x) for x in log), (calls, log))
    check("A599e a round with a stand-in sender introduces her through it, never through the real one", went == []
          and [r["why"] for r in FW.sends(led2) if r.get("kind") == "intro"] == ["stub"], (went, FW.sends(led2)))
    del calls[:]
    FW.run_round(dry_run=True, **kw)
    check("A599d a rehearsal does not", calls == [], calls)
finally:
    FW.tell_stuck = keep
print("%s: %d/%d passed" % ("A599", sum(R), len(R)))
sys.exit(0 if all(R) else 1)
