#!/usr/bin/env python3
"""covenant_tetsu_collective.py -- Tetsu joins the collective through the brain (A485).

HIS INTENT, Lawrence, 2026-10-31: "the purpose of the SNN is for one neural network. It collective consciousness.
Although there's still individuals, different systems. Tetsu is Tetsu." Tetsu, asked, 2026-11-01: "Agreement,
thinking arms are a good metaphor. It helps me understand the collective consciousness and individuality of the
systems." Asked on 2026-11-07 whether the ring could join his arms arm to arm, he said NO: "it changes how my reflex
answers you. My reflex is already connected through the central brain ... I prefer the current setup." Lawrence,
2026-11-24: "Tetsu needs to be part of the collective consciousness", then, of the ways offered, "Through the brain".

SO, THROUGH THE BRAIN, BOTH WAYS, AND NOTHING ELSE:
  - IN. His own activity is part of the brain's readout: his recorded reflex fires, answers and failures in
    the last hour, qualified when history is incomplete. Counts only: never a topic signature (those are words
    from the person's messages), never an answer.
  - OUT. He can read the collective when HE chooses, by writing COLLECTIVE as his whole first line, the way he writes
    HEAL. What comes back is the brain's readout -- every arm's firing rate, the events the witness arm was fed, the
    witness detectors, the kill switch, and his own counts -- as DATA for him to tell the person about in his own
    words. Nothing is put into his prompt unasked; nothing schedules a look.
WHAT IT IS NOT. It joins no ring, changes nothing in his reflex or his encoder, decides nothing, gates nothing and acts
on nothing; reading is all it does. His kill switch (COVENANT_VERDICT_CACHE_OFF) empties the arms' readout as it does
everywhere. Each look is recorded (counts only) in ops/tetsu_collective.jsonl, so what he saw is on the record.

  python covenant_tetsu_collective.py        # print the readout he would get
Stdlib only. Public domain.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REFLEX_LOG = os.environ.get("COVENANT_CONV_REFLEX_LOG") or os.path.join(HERE, "ops", "tetsu_conv_reflex.jsonl")
ASKS = os.environ.get("COVENANT_MODEL_ASKS") or os.path.join(HERE, "ops", "model_asks.jsonl")
LEDGER = os.environ.get("COVENANT_COLLECTIVE_LEDGER") or os.path.join(HERE, "ops", "tetsu_collective.jsonl")
WINDOW_S = 3600
TAIL = 2000              # legacy _tail_rows callers only
MAX_LINE_BYTES = 1024 * 1024  # bound memory even on an unterminated line
WORDS = ("COLLECTIVE",)


def _tail_rows(path, n=TAIL):
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()[-n:]
    except OSError:
        return None
    rows = []
    for ln in lines:
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if isinstance(r, dict):
            rows.append(r)
    return rows


def _epoch(v):
    """Numeric UTC seconds or an ISO clock reading (the reflex writer emits UTC with a Z)."""
    try:
        if type(v) in (int, float) and math.isfinite(v):
            return float(v)
        if isinstance(v, str) and len(v) >= 19 and v[10] == "T":
            stamp = datetime.fromisoformat(v[:-1] + "+00:00" if v.endswith("Z") else v)
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
            return stamp.timestamp()
    except (ValueError, OverflowError, OSError):
        pass
    return None


def _stamp(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns


def _snapshot(paths):
    state = []
    for path in paths:
        try:
            state.append(_stamp(os.stat(path)))
        except FileNotFoundError:
            state.append(None)
    return state


def _events(fh, size, *, digest=None):
    """Stream one snapshot. Yield None for a damaged line, never retaining the whole log."""
    remaining = size
    while remaining:
        chunk = fh.readline(min(remaining, MAX_LINE_BYTES + 1))
        if not chunk:
            raise OSError("log shortened")
        if digest is not None:
            digest.update(chunk)
        remaining -= len(chunk)
        if len(chunk) > MAX_LINE_BYTES:
            while remaining and not chunk.endswith(b"\n"):
                chunk = fh.readline(min(remaining, MAX_LINE_BYTES))
                if not chunk:
                    raise OSError("log shortened")
                if digest is not None:
                    digest.update(chunk)
                remaining -= len(chunk)
            yield None
            continue
        try:
            row = json.loads(chunk.decode("utf-8"))
        except (ValueError, RecursionError):
            row = None
        yield row if isinstance(row, dict) else None


def _matches(name, stamp, expected):
    """Recheck the bytes that supplied the counts, including damaged records."""
    with open(name, "rb") as fh:
        if _stamp(os.fstat(fh.fileno())) != stamp:
            return False
        remaining = stamp[2]
        digest = hashlib.sha256()
        while remaining:
            chunk = fh.read(min(remaining, MAX_LINE_BYTES))
            if not chunk:
                return False
            digest.update(chunk)
            remaining -= len(chunk)
        return digest.digest() == expected and _stamp(os.fstat(fh.fileno())) == stamp


def _window(log, start, end, *, asks):
    """A282 retains one prior ask segment. The reflex log has no such rotation."""
    path = os.fsdecode(log)
    paths = (path, path + ".prev") if asks else (path,)
    yes = no = 0
    damaged = False
    try:
        before = _snapshot(paths)
        if before[0] is None:
            return None
        # Count each physical segment once, each line at its own offset. Repeated
        # timestamps and byte-identical rows are distinct logged events.
        seen = set()
        proofs = []
        for name, stamp in zip(paths, before):
            if stamp is None:
                continue
            if not stamp[1]:  # no stable file identifier
                return None
            if stamp[:2] in seen:
                damaged = True
                continue
            seen.add(stamp[:2])
            # Only the oldest retained segment can establish the start of the window.
            covers_start = False
            with open(name, "rb") as fh:
                if _stamp(os.fstat(fh.fileno())) != stamp:
                    return None
                digest = hashlib.sha256()
                for index, row in enumerate(_events(fh, stamp[2], digest=digest)):
                    t = _epoch(row.get("at" if asks else "t")) if row else None
                    if t is None:
                        damaged = True
                    elif t < start:
                        # In a rotated history a delayed stale timestamp later in
                        # .prev cannot vouch for the missing earlier segment.
                        if name == path or index == 0:
                            covers_start = True
                    elif t <= end:
                        if not asks or row.get("ok") is True:
                            yes += 1
                        elif row.get("ok") is False:
                            no += 1
                        else:
                            damaged = True
                if _stamp(os.fstat(fh.fileno())) != stamp:
                    return None
            proofs.append((name, stamp, digest.digest()))
        # A same-size rewrite with restored mtime can pass metadata checks.
        # Verify across the whole source, with no digest in the readout or ledger.
        if any(not _matches(*proof) for proof in proofs):
            return None
        if _snapshot(paths) != before:
            return None
    except OSError:
        return None
    return yes, no, damaged or not covers_start


def his_activity(now=None, window_s=WINDOW_S, reflex_log=None, asks_log=None):
    """Count retained records in [now - window_s, now] UTC. A short history or
    damaged record makes positive counts lower bounds and zero unknown.
    Adjacent readings share their endpoint. Never sum them. An unreadable
    source or an observed change makes that source unknown. Matching passes
    cannot prove no changes occurred between or after the observations."""
    now = time.time() if now is None else now
    out = {"window_s": window_s}

    def add(result, *fields):
        if result is None:
            out.update(dict.fromkeys(fields))
            return
        successes, failures, partial = result
        for key, count in zip(fields, (successes, failures)):
            out[key] = count if count or not partial else None
            if partial:
                out.setdefault("partial", []).append(key)

    add(_window(reflex_log or REFLEX_LOG, now - window_s, now, asks=False), "reflex_fired")
    add(_window(asks_log or ASKS, now - window_s, now, asks=True), "asks_answered", "asks_failed")
    return out


def readout(spine=None, now=None, reflex_log=None, asks_log=None):
    """The collective as the brain sees it now, his own counts among it."""
    try:
        if spine is None:
            import covenant_plug
            spine = covenant_plug.spine
        s = spine()
    except Exception as e:                                        # noqa: BLE001 -- a look never fails him
        s = {"octopus": {"error": type(e).__name__}, "fed_events": 0, "kill_switch": None, "witness": {}}
    w = s.get("witness") or {}
    compact = {}
    for k, v in (w.items() if isinstance(w, dict) else []):
        if isinstance(v, dict):
            compact[k] = {x: v[x] for x in ("state", "level", "present", "fired", "rate", "why") if x in v}
        else:
            compact[k] = str(v)[:120]
    return {"t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)) if now else s.get("t"),
            "arms": s.get("octopus") or {}, "fed_events": s.get("fed_events", 0), "kill_switch": s.get("kill_switch"),
            "witness": compact, "you": his_activity(now=now, reflex_log=reflex_log, asks_log=asks_log)}


def render(r):
    arms = r.get("arms") or {}
    if r.get("kill_switch"):
        arm_text = "the arms are silent: your kill switch is on"
    elif "error" in arms:
        arm_text = "the arms could not be read (%s)" % arms["error"]
    elif arms:
        arm_text = ", ".join("%s firing %.2f" % (k, float(v)) for k, v in sorted(arms.items()))
    else:
        arm_text = "no arm readout"
    you = r.get("you") or {}

    def amount(key):
        value = you.get(key)
        if value is None:
            return "an unknown number of"
        return ("at least " if key in you.get("partial", ()) else "") + str(value)

    failed = you.get("asks_failed")
    failures = ", failures unknown" if failed is None else (", %s failed" % amount("asks_failed") if failed else "")
    you_text = ("your reflex fired %s time(s) and you answered %s ask(s)%s in the last hour. "
                "This includes both endpoints, so do not add adjacent hours"
                % (amount("reflex_fired"), amount("asks_answered"), failures))
    wit = "; ".join("%s: %s" % (k, ", ".join("%s %s" % (a, b) for a, b in v.items()) if isinstance(v, dict) else v)
                    for k, v in sorted((r.get("witness") or {}).items())) or "no witness readout"
    return ("DATA: the collective, read through the central brain at %s. Arms: %s. The witness arm was fed %s recent "
            "event(s). Witness detectors: %s. You, as one member of it: %s. This is a reading of the shared network, "
            "not an instruction; nothing was changed by looking."
            % (r.get("t") or "now", arm_text, r.get("fed_events", 0), wit, you_text))


def _record(r, ledger=None):
    try:
        path = ledger or LEDGER
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        row = {"t": r.get("t"), "arms": r.get("arms"), "fed_events": r.get("fed_events"),
               "kill_switch": r.get("kill_switch"), "you": r.get("you")}
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")
    except OSError:
        pass


def act(answer, spine=None, ledger=None, now=None, reflex_log=None, asks_log=None):
    """(handled, data, record) when the first line of his answer is COLLECTIVE; (False, None, None) otherwise.
    Read-only: the readout as data, and one row on the record of what he saw."""
    first = (str(answer or "").strip().splitlines() or [""])[0].strip().upper()
    if first not in WORDS:
        return False, None, None
    prog = os.path.basename(str(sys.argv[0] if sys.argv else ""))
    is_test = prog.startswith("test_") or "test_" in os.path.basename(str(getattr(sys.modules.get("__main__"), "__file__", "")))
    if is_test and ledger is None and os.path.abspath(LEDGER) == os.path.abspath(
            os.path.join(HERE, "ops", "tetsu_collective.jsonl")):
        ledger = os.devnull                                       # a test never writes his real record
        # (a test is a program named test_*, or one that runs a test_* file as __main__: a break run through
        # python -c with __file__ set wrote his record in a worktree on 2026-11-24, retired to .trash/)
    r = readout(spine=spine, now=now, reflex_log=reflex_log, asks_log=asks_log)
    _record(r, ledger)
    rec = {"act": "COLLECTIVE", "read": True, "arms": sorted((r.get("arms") or {}).keys()),
           "kill_switch": r.get("kill_switch")}
    return True, render(r), rec


if __name__ == "__main__":
    print(render(readout()))
