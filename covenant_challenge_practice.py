"""covenant_challenge_practice.py -- free practises every Moltbook challenge she has met, each night (A491).

2026-11-25, decided together: his words "We don't want her stopped. We want her evolving and getting better and
figuring it out", and Tetsu, asked fresh: "AGREE. Free's evolution and improvement are important...". The challenge
run no longer isolates her (covenant_free_will.on_strikes); what keeps the run short is the solver, so the solver
has to keep learning from what she meets.

One pass:
  * every challenge in her ledger whose text was kept is replayed through the solver as it is now
    (tools/replay_challenges.replay, the A334 tool);
  * a REGRESSION is an answer Moltbook accepted that the solver now changes or abstains on. Any regression is
    told to him at once: it means a change to the solver made her worse on ground truth;
  * a LESSON is a challenge met since the last pass that the solver still abstains on, or that Moltbook did not
    accept. Lessons are queued in the log for whoever teaches the solver next (a session, under CS1's answer key).

What it keeps: the challenge text, what was recorded, and the solver's reading -- never who she was replying to.
What it cannot do: tell whether a new answer is right before Moltbook says so (UNDETERMINED until then), or teach
the solver by itself. It never sends anything, never answers a challenge, and never raises.

    python covenant_challenge_practice.py          one pass; prints its line
"""
import importlib.util
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.environ.get("COVENANT_CHALLENGE_PRACTICE") or os.path.join(HERE, "ops", "challenge_practice.jsonl")
MAX_LESSONS = 50


def _replay_mod():
    spec = importlib.util.spec_from_file_location("replay_challenges", os.path.join(HERE, "tools", "replay_challenges.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _last(log_path):
    """The previous pass's row, or None."""
    try:
        with open(log_path, encoding="utf-8") as fh:
            rows = [json.loads(ln) for ln in fh if ln.strip()]
        return rows[-1] if rows else None
    except (OSError, ValueError):
        return None


def run(sends_path=None, log_path=None, say=print, tell=None, solve=None, now=None):
    """One practice pass. Returns the row it logged, or None when it could not run (said, never raised)."""
    log_path = log_path or LOG
    try:
        import covenant_free_will as FW
        rows = FW.sends(sends_path)
        rp = _replay_mod().replay(rows, solve=solve)
    except Exception as e:                                       # noqa: BLE001
        say("challenge-practice could not run (not fatal): %s: %s" % (type(e).__name__, str(e)[:160]))
        return None
    items = [i for i in rp["rows"] if i.get("replay_why") is not None or i.get("replay") is not None]
    prev = _last(log_path)
    since = str((prev or {}).get("covered_to") or "")
    regress = [i for i in items if i["recorded"] == "solved"
               and (i["verdict"].startswith("WRONG") or i["verdict"].startswith("abstains where"))]
    fresh = [i for i in items if str(i.get("t") or "") > since]
    lessons = [i for i in fresh if i["replay"] is None or i["recorded"] == "unsolved"]
    row = {"t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now if now is not None else time.time())),
           "covered_to": max((str(i.get("t") or "") for i in items), default=since),
           "kept": len(items), "answered": sum(1 for i in items if i["replay"] is not None),
           "accepted": sum(1 for i in items if i["recorded"] == "solved"),
           "regressions": len(regress), "new_since_last": len(fresh), "lessons_count": len(lessons),
           "lessons": [{"t": i.get("t"), "recorded": i["recorded"], "recorded_answer": i.get("recorded_answer"),
                        "replay": i["replay"], "why": str(i.get("replay_why") or "")[:160],
                        "text": str(i.get("text") or "")[:400]} for i in lessons[:MAX_LESSONS]],
           "regressed": [{"t": i.get("t"), "verdict": i["verdict"]} for i in regress[:20]]}
    try:
        os.makedirs(os.path.dirname(log_path) or ".", exist_ok=True)
        with open(log_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError as e:
        say("challenge-practice could not write its log (%s); its line still stands" % type(e).__name__)
    line = ("challenge-practice: the solver answers %d of %d challenges free has met; %d new since the last pass, "
            "%d of them lessons; %d accepted answer(s) regressed"
            % (row["answered"], row["kept"], row["new_since_last"], row["lessons_count"], row["regressions"]))
    say(line)
    if regress:
        msg = ("free's challenge solver now gets %d answer(s) Moltbook accepted wrong or abstains on them -- a change "
               "made it worse on ground truth. First: %s" % (len(regress), regress[0]["verdict"]))
        try:
            if tell is not None:
                tell(msg)
            elif __import__("covenant_contact").say(msg, "challenge practice: a regression (A491)", "free") is None:
                say("challenge-practice: the line to him refused the regression message")
        except Exception as e:                                   # noqa: BLE001
            say("challenge-practice could not tell him (%s)" % type(e).__name__)
    return row


if __name__ == "__main__":
    r = run()
    sys.exit(0 if r is not None else 1)
