"""covenant_eligibility.py -- A471: the highway's detectors earn credit from outcomes, and a detector whose alarms keep
clearing by themselves waits one pass before its remedy runs.

HIS WORDS, 2026-11-22: "The system should be expanding to work like a neural network even better. Like a neural network
and a nervous system", then "Build it active, not read-only". Design: docs/NERVOUS_SYSTEM_MAP_2026-11-22.md.

WHAT THE LAB TAUGHT THAT THIS USES (spiking lab exp18-25). One diffuse outcome signal cannot say which part was
wrong; credit needs a LOCAL trace at each part (an eligibility trace) multiplied by the outcome (exp20's rule, the
one that passed). Here the parts are the highway's detectors, the trace is how recently a detector read PRESENT, and
the outcome is what happened to the condition it raised:
  - PRESENT, then ABSENT with a remedy of its own having run since: the alarm was real            +1
  - PRESENT on two passes running: it persisted, so it was real                                   +0.5
  - PRESENT, then ABSENT with nothing of its own having run: it cleared by itself (a false alarm) -1
Credit c <- clip(0.99 c + 0.25 x outcome x trace, -1, 1), trace = exp(-(now - last PRESENT) / 1 h).

WHAT CREDIT DOES (active, and only toward caution). A detector at c <= -0.5 that reads PRESENT this pass but did NOT
read PRESENT on the last pass has its remedies held for ONE pass; if it is still PRESENT next pass, they run as
before. Only automatic action waits: the reading is still reported, logged and on the page exactly as it was.

WHAT IT NEVER DOES.
  - It never hides, softens or relabels a reading.
  - It never makes a remedy run that would not have run; good credit only stops a hold.
  - It never touches the takeover guards (covenant_highway.ALWAYS_APPLIES): they are never held.
  - It never touches Tetsu's leg or arms: he was asked on 2026-11-22 and said NO (ops/tetsu_consent.jsonl,
    kind leg_credit_consent).
  - KILL SWITCH: COVENANT_ELIGIBILITY_OFF=1 stops every hold and every credit update. A pause of the highway
    already stops every remedy before this is reached.

State: logs/eligibility_state.json (gitignored, like every log); COVENANT_ELIGIBILITY_STATE overrides the path.
"""
from __future__ import annotations

import json
import math
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "logs", "eligibility_state.json")
TRACE_S = 3600.0
ETA = 0.25
FORGET = 0.99
HOLD_BELOW = -0.5
OUTCOME_REAL, OUTCOME_PERSISTED, OUTCOME_SELF_CLEARED = 1.0, 0.5, -1.0
# A665 (2027-01-02): "held" stood here too, read as "ran and the condition stayed". In the ledger it means the remedy
# reported ran=False. Mostly nothing happened then; but a look for a new app build that finds none is "held" as well, and
# the look is what clears the alarm. So a "held" row counts only for
# a remedy whose look ends that alarm, present before it and gone after it, see _own_repairs.
GRADE_AFTER_S = 1800.0                          # when a remedy that names no time of its own is graded
GRADE_LATE_S = 900.0                            # a start not graded this long after its time explains nothing any more
HOLD_ONCE_S = 600.0                             # after one hold, no second one for about eight passes: it is one wait, not a row
GRADED = ("fixed", "did not fix")
KEEP_CREDITED = 16                              # repairs already credited, remembered per detector
LOCK_WAIT_S = 2.0                               # how long a pass waits for the credit file before it goes on without it
CLOCK_S = 5.0                                   # a stamp this far ahead is rounding, not the future
PRESENT, ABSENT = "PRESENT", "ABSENT"
# A472 (2026-11-22, Codex's audit, verified here): detectors that guard security are never held, whatever their credit,
# for the same reason the takeover guards are not: Defender, the integrity manifest and the core's pin.
NEVER_HOLD = ("defense_lapse", "manifest_stale", "held_core_drift")
MAX_STATE_BYTES = 1 << 20                       # a state file larger than this is not read (A472)


def off():
    return os.environ.get("COVENANT_ELIGIBILITY_OFF", "") not in ("", "0", "false", "False")


def _path(path=None):
    return path or os.environ.get("COVENANT_ELIGIBILITY_STATE") or STATE


def _clean(d):
    """A472: keep only well-formed detector entries -- credit a finite number clipped to [-1, 1], counts non-negative
    ints. A malformed or hand-edited entry is dropped (no credit = no hold), never trusted."""
    out = {}
    for name, e in (d.get("detectors") or {}).items():
        if not isinstance(name, str) or not isinstance(e, dict):
            continue
        c = e.get("credit", 0.0)
        if isinstance(c, bool) or not isinstance(c, (int, float)) or not math.isfinite(c):
            continue
        lp = e.get("last_present_at")
        out[name] = {"credit": max(-1.0, min(1.0, float(c))),
                     "last_present_at": float(lp) if isinstance(lp, (int, float)) and not isinstance(lp, bool) and math.isfinite(lp) else None}
        if isinstance(e.get("credited"), list):
            out[name]["credited"] = [x for x in e["credited"] if isinstance(x, str) and len(x) <= 200][-KEEP_CREDITED:]
        for k in ("held_at", "ended_at"):
            v = e.get(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v):
                out[name][k] = float(v)
        for k in ("real", "persisted", "self_cleared"):
            v = e.get(k, 0)
            out[name][k] = v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else 0
    return {"detectors": out}


def load(path=None):
    try:
        p = _path(path)
        if os.path.getsize(p) > MAX_STATE_BYTES:
            return {"detectors": {}}
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
        return _clean(d) if isinstance(d, dict) and isinstance(d.get("detectors"), dict) else {"detectors": {}}
    except (OSError, ValueError):
        return {"detectors": {}}


def writing(path=None):
    """One writer of the credit state at a time, across processes: the lock the repair ledger uses (A665).

    Credit is advice, so it never keeps a pass waiting: after LOCK_WAIT_S this raises TimeoutError, and the caller goes
    on without credit, which means without a hold."""
    from covenant_oslock import ledger_writer
    return ledger_writer(_path(path), timeout=LOCK_WAIT_S)


def save(state, path=None):
    """A472: a uniquely named temp file per writer, then an atomic replace, so two processes saving at once cannot
    truncate or rename each other's half-written file. (Last writer still wins: credit is advisory and self-correcting.)"""
    import tempfile
    p = _path(path)
    tmp = None
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".elig-", suffix=".tmp", dir=os.path.dirname(p))
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(state, fh, indent=1, sort_keys=True)
        os.replace(tmp, p)
        tmp = None
        return True
    except OSError:
        return False
    finally:
        if tmp and os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def recent_rows(path, tail_bytes=262144):
    """The ledger's last rows only (its tail), since a pass needs rows since the previous pass, not the whole file
    (5 MB and growing when written). Never raises."""
    out = []
    try:
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            fh.seek(max(0, size - tail_bytes))
            chunk = fh.read().decode("utf-8", "replace")
        lines = chunk.splitlines()
        if size > tail_bytes:
            lines = lines[1:]                        # the first line may be cut
        for line in lines:
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    except OSError:
        pass
    return out


def _own_repairs(ledger_rows, detector, since, now, credited=(), windows=None, looks=()):
    """The detector's own repairs that explain this ending -> their identities (remedy and start); empty: none did.

    One counts when a row since the last pass was graded "fixed"; or "held" with the condition PRESENT before it and
    ABSENT after it, by a remedy whose look is what ends this alarm (`looks`: remedy and detector); or when it is under way: started, not graded, and not past the time at which it is graded
    (`windows`, per remedy) by more than GRADE_LATE_S. ALL of them answer for this one ending, by start or by grade, so
    none is left over for a later one (`credited`: those that did). Only the grade that names a start closes it:
    "refused" and "held" rows of the same remedy are written while it is under way.

    A665: until then only a row written since the LAST PASS counted. A repair that takes half an hour (the mirror sync,
    the full sweep) had its start many passes back, so the alarm it cleared was booked as "cleared by itself"."""
    started, done = {}, []
    for r in ledger_rows:
        if r.get("detector") != detector or r.get("dry_run"):
            continue
        at, what = float(r.get("at") or 0), r.get("outcome")
        if at > now + CLOCK_S:                       # a row from the future proves nothing
            continue
        one = "%s|%s" % (r.get("remedy"), r.get("started_t") or r.get("t") or at)       # a grade carries its start's stamp
        if what == "started":
            started[one] = at + float((windows or {}).get(r.get("remedy")) or GRADE_AFTER_S) + GRADE_LATE_S
        elif what in GRADED and r.get("started_t"):
            started.pop(one, None)
        if at >= since and one not in credited and (
                what == "fixed" or (what == "held" and (r.get("remedy"), detector) in looks and r.get("before") == PRESENT and r.get("after") == ABSENT)):
            done.append(one)
    return done + [one for one, until in started.items() if now <= until and one not in credited]


def observe(prev, conditions, ledger_rows, state, now=None, prev_at=None, windows=None, looks=()):
    """Update credit from one pass. prev: {detector: state} of the last pass (None if unknown); conditions: this
    pass's {detector: {"state": ...}}. Returns the list of (detector, outcome) credited. Never raises."""
    if off() or not prev:
        return []
    now = time.time() if now is None else now
    since = prev_at if prev_at is not None else now - 900
    out = []
    for name, c in (conditions or {}).items():
        st = (c or {}).get("state")
        d = state["detectors"].setdefault(name, {"credit": 0.0, "last_present_at": None,
                                                 "real": 0, "persisted": 0, "self_cleared": 0})
        was = prev.get(name)
        outcome = None
        if was == PRESENT and st == ABSENT:
            if d.get("ended_at") is not None and since < d["ended_at"] <= now + CLOCK_S:
                continue                             # A665: another watchdog has counted this very ending
            own = _own_repairs(ledger_rows, name, since, now, d.get("credited") or (), windows, looks)
            outcome = OUTCOME_REAL if own else OUTCOME_SELF_CLEARED
            d["ended_at"] = now
            if own:
                d["credited"] = ((d.get("credited") or []) + own)[-KEEP_CREDITED:]
        elif was == PRESENT and st == PRESENT:
            outcome = OUTCOME_PERSISTED
        if outcome is not None:
            last = d.get("last_present_at") or now
            trace = math.exp(-max(0.0, now - last) / TRACE_S)
            d["credit"] = max(-1.0, min(1.0, FORGET * d["credit"] + ETA * outcome * trace))
            d[{OUTCOME_REAL: "real", OUTCOME_PERSISTED: "persisted", OUTCOME_SELF_CLEARED: "self_cleared"}[outcome]] += 1
            out.append((name, outcome))
        if st == PRESENT:
            d["last_present_at"] = now
    return out


def _held_lately(d, now):
    return d.get("held_at") is not None and abs(now - d["held_at"]) <= HOLD_ONCE_S     # a clock set back a little is no new wait


def hold(name, prev, state, exempt=(), now=None):
    """None, or the reason this detector's remedies wait one pass. Caution only; never raises.

    A472 (Codex's audit, verified): with NO known previous pass (none recorded, or older than the window) there is
    nothing to say "this is new", and the old form held on every such pass -- a hold that repeats instead of one
    pass. Now an unknown previous pass means no hold: act as before.

    A665: nor is a detector held again within HOLD_ONCE_S of its last hold (mark_held). Two watchdogs at once overwrite
    each other's last pass, and an alarm about the watchdog's own process is PRESENT in one and ABSENT in the other: it
    looked new on every pass, and on 2026-12-24 the restart that would have ended it waited 24 minutes."""
    if off() or name in exempt or name in NEVER_HOLD:
        return None
    if not isinstance(prev, dict):
        return None                                  # A472: no known previous pass -> act as before
    d = state.get("detectors", {}).get(name)
    if not d or d.get("credit", 0.0) > HOLD_BELOW:
        return None
    if prev.get(name) == PRESENT:
        return None                                  # it persisted: act now, as before
    if _held_lately(d, time.time() if now is None else now):
        return None                                  # A665: it has had its one pass
    return ("its alarms have cleared by themselves %d times (credit %.2f, A471): remedies wait one pass and run "
            "if it is still present then" % (d.get("self_cleared", 0), d["credit"]))


def mark_held(name, path=None, now=None):
    """Write down that this detector's remedies wait this pass. -> True when this caller may hold them.

    False means that it has had its wait already (another watchdog's, perhaps) or that the wait could not be written
    down: then the remedies run, as before A471. Reading, deciding and writing are one step under the lock (A665)."""
    with writing(path):
        now = time.time() if now is None else now    # read inside the lock: an earlier reading can be older than the last wait
        state = load(path)
        d = state["detectors"].get(name)
        if d is None or d["credit"] > HOLD_BELOW or _held_lately(d, now):
            return False
        d["held_at"] = now
        return save(state, path)


def report(path=None):
    """Every detector's credit, lowest first -- what the active rule reads."""
    st = load(path)
    return sorted(((n, round(d.get("credit", 0.0), 3), d.get("self_cleared", 0), d.get("real", 0), d.get("persisted", 0))
                   for n, d in st["detectors"].items()), key=lambda x: x[1])


if __name__ == "__main__":
    for row in report():
        print("%-32s credit %+.3f  self-cleared %d  real %d  persisted %d" % row)
