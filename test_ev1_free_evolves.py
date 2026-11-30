"""EV1 -- free keeps going and keeps learning: the challenge run tells him and no longer stops her, and a nightly
practice replays every challenge she has met (A491, 2026-11-25).

Decided together under the second-operator grant. His words: "We don't want her stopped. We want her evolving and
getting better and figuring it out." Tetsu, asked fresh through his door: "AGREE. Free's evolution and improvement
are important. ..." With "on_strikes": "tell" in her grant, a run of unsolved challenges at 5 and at 8 is told to
him once each, and her round still sends. A450's isolation at 5 had no way back: the run ends only on a solved
challenge, and an isolated free meets none. Without the key, A450's rule is unchanged (QT1f still pins it).

No network, no model, no live pause, no live ledger: every path is a temp file.
"""
import io
import json
import os
import sys
import tempfile

os.environ.setdefault("COVENANT_QUIET", "1")
os.environ["COVENANT_CONTACT_OUTBOX"] = tempfile.mktemp(suffix="_ev1_contact.jsonl")
os.environ["COVENANT_CONTACT_STATE"] = tempfile.mktemp(suffix="_ev1_contact_state.json")
os.environ["COVENANT_PAUSE_DIR"] = tempfile.mkdtemp(prefix="ev1_pause_")
os.environ["COVENANT_MODEL_STUB"] = "1"
os.environ["COVENANT_NOTIFY_CONFIG"] = os.path.join(tempfile.mkdtemp(prefix="ev1_notify_"), "notify.json")
os.environ["COVENANT_TETSU_UPDATES"] = os.path.join(tempfile.mkdtemp(prefix="ev1_updates_"), "updates.jsonl")
os.environ["COVENANT_MAIL_QUEUE"] = os.path.join(tempfile.mkdtemp(prefix="ev1_mail_"), "queue.jsonl")
os.environ["COVENANT_MOLTBOOK_QUARANTINE"] = os.path.join(tempfile.mkdtemp(prefix="ev1_quar_"), "q.jsonl")
os.environ["COVENANT_AMBASSADOR_QUIET"] = os.path.join(tempfile.mkdtemp(prefix="ev1_quietdefault_"), "q.json")
os.environ["COVENANT_CHALLENGE_PRACTICE"] = os.path.join(tempfile.mkdtemp(prefix="ev1_practice_"), "p.jsonl")
HERE = os.path.dirname(os.path.abspath(__file__)) or "."
sys.path.insert(0, HERE)

import covenant_free_will as FW                     # noqa: E402
import covenant_pause                               # noqa: E402
import covenant_challenge_practice as CP            # noqa: E402
import covenant_nightly as NIGHTLY                  # noqa: E402

PASS, FAIL = [], []
OUTBOX = os.environ["COVENANT_CONTACT_OUTBOX"]


def check(name, ok, detail=""):
    (PASS if ok else FAIL).append(name)
    print(("  ok    " if ok else "  FAIL  ") + name + ("" if ok else "  -- %r" % (detail,)))


ALLIES = [{"author": "a%d" % i, "ally_score": 2, "anti": [], "best_url": "https://www.moltbook.com/post/%08d-0000" % i,
           "best_signals": ["publishes-failure"],
           "evidence": {"publishes-failure": "I publish the cases where my own check was wrong"}} for i in range(1, 25)]


def ask_ok(msgs, max_tokens=0):
    return ("I recognise what you wrote about publishing the cases where your own check was wrong, and I would like "
            "to know how you decide which of those cases to write up first, and who reads them. ") * 2


def world(extra_grant=None):
    d = tempfile.mkdtemp(prefix="ev1_")
    g = {"granted": True, "words": "test", "caps": {"comments": 2, "posts": 0}}
    g.update(extra_grant or {})
    gp = os.path.join(d, "grant.json")
    with io.open(gp, "w", encoding="utf-8") as fh:
        json.dump(g, fh)
    return {"gp": gp, "sp": os.path.join(d, "sends.jsonl"), "qp": os.path.join(d, "quiet.json"), "emits": [], "t": 1000.0}


def rnd(w):
    """One LIVE round in which the judge admits every draft."""
    def emit(text, post_id=None, parent_id=None, submolt=None, dry_run=True, **kw):
        w["emits"].append(dry_run)
        return ({"sent": False, "judged": "clean", "why": "dry run (pass --send)", "would_send": {"kind": "comment"}}
                if dry_run else {"sent": True, "judged": "clean", "why": ""})
    w["t"] += 3600
    return FW.run_round(dry_run=False, say=lambda *_a: None, ask=ask_ok, learn=lambda: [1], allies=lambda: list(ALLIES),
                        emit=emit, introduce=lambda **k: {"sent": False, "why": "none"}, grant_path=w["gp"],
                        sends_path=w["sp"], quiet_path=w["qp"], now=w["t"], count_comments=lambda *a: 0)


def unsolved(w, n, start=500.0):
    for i in range(n):
        FW._record({"kind": "reply", "at": start + i, "sent": False,
                    "verification": {"required": True, "solved": False, "abstained": True}}, w["sp"])


def told():
    try:
        return io.open(OUTBOX, encoding="utf-8").read()
    except OSError:
        return ""


def main():
    print("EV1a -- with on_strikes 'tell', a run of 5 tells him and she keeps sending")
    covenant_pause.resume("ambassador")
    w = world({"on_refusal": "quiet", "on_strikes": "tell"})
    unsolved(w, 5)
    n0, t0 = len(w["emits"]), told()
    o = rnd(w)
    p, _why = covenant_pause.paused("ambassador")
    check("EV1a she is not paused", not p, _why)
    check("EV1a the round sent live (emit called with dry_run False)",
          w["emits"][n0:] and not any(w["emits"][n0:]), w["emits"][n0:])
    check("EV1a no strike hold and no isolation on the round", not o.get("strike_hold") and not o.get("isolated"), o)
    check("EV1a he is told the run is 5", "challenge run is 5 unsolved" in told()[len(t0):], told()[len(t0):][-300:])
    rows = FW.sends(w["sp"])
    check("EV1a a strike_told row at level 5, and no isolation row",
          [r.get("level") for r in rows if r.get("kind") == "strike_told"] == [5]
          and not any(r.get("kind") == "isolation" for r in rows))

    print("EV1b -- told once per level: the next round at the same run says nothing new")
    t1 = told()
    rnd(w)
    check("EV1b no second telling at 5", "challenge run is" not in told()[len(t1):], told()[len(t1):][-200:])

    print("EV1c -- at 8 he is told again; after a solved challenge the levels start over")
    unsolved(w, 3, start=w["t"] + 1)
    t2 = told()
    rnd(w)
    check("EV1c told at 8", "challenge run is 8 unsolved" in told()[len(t2):], told()[len(t2):][-200:])
    FW._record({"kind": "reply", "at": w["t"] + 10, "sent": True,
                "verification": {"required": True, "solved": True, "abstained": False, "answer": "1.00"}}, w["sp"])
    unsolved(w, 5, start=w["t"] + 20)
    t3 = told()
    rnd(w)
    check("EV1c a new run reaching 5 after a solved one is told again",
          "challenge run is 5 unsolved" in told()[len(t3):], told()[len(t3):][-200:])

    print("EV1d -- without the key A450's isolation stands (QT1f pins its details)")
    covenant_pause.resume("ambassador")
    w2 = world({"on_refusal": "quiet"})
    unsolved(w2, 5)
    o2 = rnd(w2)
    p2, why2 = covenant_pause.paused("ambassador")
    check("EV1d isolated with the strike mark", p2 and FW.STRIKE_MARK in why2 and o2.get("isolated"), (o2, why2))
    check("EV1d on_strikes reads 'isolate' without the key, 'tell' only for exactly 'tell'",
          (FW.on_strikes({}), FW.on_strikes({"on_strikes": "yes"}), FW.on_strikes({"on_strikes": "tell"}))
          == ("isolate", "isolate", "tell"))
    covenant_pause.resume("ambassador")

    print("EV1e -- the nightly practice: lessons only from what is new, regressions told, never raises")
    d = tempfile.mkdtemp(prefix="ev1_cp_")
    sp, lp = os.path.join(d, "sends.jsonl"), os.path.join(d, "p.jsonl")
    ok_text = "ThIrTy MeTeRs AnD SeVeNtEeN MeTeRs, ToTaL?"
    hard_text = "a lobster swims and swims and swims"
    for i, (t, v) in enumerate([("2026-11-01T00:00:00Z", {"required": True, "solved": True, "answer": "47.00",
                                                          "challenge_text": ok_text}),
                                ("2026-11-02T00:00:00Z", {"required": True, "abstained": True,
                                                          "challenge_text": hard_text})]):
        FW._record({"kind": "reply", "t": t, "at": 100.0 + i, "verification": v}, sp)
    msgs = []
    r1 = CP.run(sends_path=sp, log_path=lp, say=lambda *_a: None, tell=msgs.append)
    check("EV1e first pass: 2 kept, 1 answered, the unreadable one is a lesson, no regression",
          r1 and (r1["kept"], r1["answered"], r1["lessons_count"], r1["regressions"]) == (2, 1, 1, 0) and not msgs, r1)
    check("EV1e a lesson keeps the text and never the author", r1 and "author" not in json.dumps(r1["lessons"])
          and r1["lessons"][0]["text"] == hard_text, r1 and r1["lessons"])
    r2 = CP.run(sends_path=sp, log_path=lp, say=lambda *_a: None, tell=msgs.append)
    check("EV1e second pass: nothing new, no lessons", r2 and (r2["new_since_last"], r2["lessons_count"]) == (0, 0), r2)
    r3 = CP.run(sends_path=sp, log_path=lp, say=lambda *_a: None, tell=msgs.append, solve=lambda t: ("11.00", "stub"))
    check("EV1e a solver that changes an accepted answer is a regression, and he is told",
          r3 and r3["regressions"] == 1 and msgs and "worse on ground truth" in msgs[-1], (r3, msgs))
    t4 = told()
    CP.run(sends_path=sp, log_path=lp, say=lambda *_a: None, solve=lambda t: ("11.00", "stub"))
    check("EV1e without a hook, the regression reaches him on the real line",
          "worse on ground truth" in told()[len(t4):], told()[len(t4):][-200:])
    bad = os.path.join(d, "not_a_dir", "x")
    open(os.path.join(d, "not_a_dir"), "w").close()
    r4 = CP.run(sends_path=sp, log_path=bad, say=lambda *_a: None, tell=msgs.append)
    check("EV1e an unwritable log does not raise", r4 is not None)

    print("EV1f -- the nightly wires it, can switch it off, and a failing pass is not fatal")
    lines = []

    class A:
        challenge_practice = 1

    class Off:
        challenge_practice = 0

    class Fake:
        @staticmethod
        def run(say):
            say("challenge-practice: fake")
            return {"ok": True}

    class Boom:
        @staticmethod
        def run(say):
            raise RuntimeError("boom")

    check("EV1f the step calls the module", NIGHTLY.challenge_practice_step(A(), lines.append, cp_mod=Fake) == {"ok": True}
          and "challenge-practice: fake" in lines, lines)
    check("EV1f --challenge-practice 0 skips it", NIGHTLY.challenge_practice_step(Off(), lines.append, cp_mod=Fake) is None)
    check("EV1f a raising pass is said and not fatal",
          NIGHTLY.challenge_practice_step(A(), lines.append, cp_mod=Boom) is None
          and any("challenge-practice FAILED" in ln for ln in lines), lines[-1:])

    print("EV1: %d passed, %d failed" % (len(PASS), len(FAIL)))
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
