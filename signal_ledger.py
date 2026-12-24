#!/usr/bin/env python3
"""
signal_ledger.py -- the writer Rule 5 never had.

THE HOLE THIS FILLS (found 2026-09-06)
  covenant_trader.py blocks every live order until `sealed_signals` reaches
  min_sealed_signals (30). It reads that counter, initialises it to 0, and
  NOTHING in the repository ever increments it. signal_watch.py, which
  MY_STRATEGY.md names as the scorer, was never scheduled and never wrote a
  record. So Rule 5 was a gate with no key: it could not clear on evidence,
  only by someone lowering the number.

WHAT A SIGNAL IS HERE
  The trader's one timing rule is the 200-day line: each asset is UP or DOWN
  against it, and the rule acts only when that FLIPS. Every daily cycle already
  seals the per-asset regime to the chain before the outcome exists. This file
  turns those sealed calls into a scored record, the same way signal_watch.py
  does for its SMA cross:

    * the first time an asset is seen, its regime is recorded as an OPEN call
      (sealed_at, entry price, regime);
    * while the regime holds, nothing happens -- it is one call, not one per day
      (a book of correlated assets re-read daily is not thirty trials);
    * when the regime FLIPS, the open call is SETTLED at the flip price:
      side = +1 for UP, -1 for DOWN, ret = side * move - round-trip costs,
      and a new open call begins with the new regime.

  A settled call is one signal. Thirty of them is the Rule 5 count. The
  VERDICT is the same test signal_watch.py applies: mean return after costs
  must be positive AND the win run must be rarer than 1-in-20 under a no-edge
  coin flip (p <= 0.05). Count alone is not evidence, so the trader's gate
  checks both (rule5_require_significance, default true).

WHY IT IS SLOW, AND WHY THAT IS RIGHT
  200-day regimes flip a few times a year per asset. Across the book that is
  perhaps 30 settled calls in several months. That is the honest cadence of
  the rule the trader actually uses. A faster counter would have to come from
  a different signal (hourly SMA crosses), and scoring THAT would say nothing
  about THIS.

  No backfill. A call sealed after its outcome is known is not a prediction.
  The chain holds the trader's earlier sealed cycles, but the ledger starts
  counting from the first cycle that runs with this file present.

WHERE IT LIVES
  ~/.covenant/regime_signals.jsonl (next to trader_state.json, outside the
  synced folder). Rows carry symbol, regime, prices and returns -- no
  quantities, no dollar values, no credentials.

USAGE
  python signal_ledger.py            # print the track record and the verdict
  (covenant_trader.py calls record_cycle() every cycle; nothing else needed)
LICENCE: public domain.
"""
from __future__ import annotations

import json
import math
import os
import statistics
import time

HOME = os.path.expanduser("~")
LEDGER = os.environ.get("COVENANT_SIGNAL_LEDGER") or os.path.join(
    HOME, ".covenant", "regime_signals.jsonl")

# Round-trip cost charged against every settled call: the maker fee both ways
# at Advanced Trade's entry tier (60 bps), plus spread and slippage.
# Pessimistic on purpose: a signal that only works before costs is not a
# signal.
COST_BPS = 60 * 2 + 10

MIN_SIGNALS = 30
MAX_P = 0.05


def _scan(path=LEDGER):
    """(rows, lines whose bytes are not text). A601: one bad byte used to raise out of here and stop the day's plan
    from being written. It is now read around -- and Rule 5 does not clear while such a line is there, as before."""
    rows, damaged = [], 0
    if not os.path.exists(path):
        return rows, damaged
    with open(path, "rb") as fh:
        for raw in fh:
            try:
                line = raw.decode("utf-8").strip()
            except UnicodeDecodeError:
                damaged += 1
                continue
            if line:
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue      # a torn line is skipped, never guessed at
    return rows, damaged


def _read(path=LEDGER):
    return _scan(path)[0]


def _append(row, path=LEDGER):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(row, sort_keys=True) + "\n")


def _open_calls(rows):
    """Latest OPEN row per symbol (a row is open until a 'settled' row with the
    same open_id follows it)."""
    settled_ids = {r["open_id"] for r in rows if r.get("kind") == "settled"}
    out = {}
    for r in rows:
        if r.get("kind") == "open" and r["open_id"] not in settled_ids:
            out[r["sym"]] = r
    return out


def _day(ts):
    # LOCAL date, like roll_day() and the 09:00 local scheduled task. A UTC
    # date would split one local trading day in two after 20:00 Eastern.
    return time.strftime("%Y-%m-%d", time.localtime(ts))


def record_cycle(positions, now=None, path=LEDGER, cost_bps=COST_BPS,
                 min_signals=MIN_SIGNALS):
    """Feed one cycle's positions (dicts with sym, px, regime, and optionally
    s200). Opens calls for new symbols, settles calls whose regime flipped.
    Returns the summary() after recording."""
    now = int(now if now is not None else time.time())
    rows, damaged = _scan(path)
    if damaged:
        return summary(path, min_signals=min_signals)     # as before A601: nothing is added to a damaged ledger
    # ONE READ PER LOCAL DAY. The rule is a 200-day line against a DAILY close,
    # and TRADER_TASK.bat runs once for that reason. An operator or a test
    # re-running the trader within the day would otherwise turn intraday
    # noise around the line into "flips" (measured 2026-09-06: three same-day
    # re-runs settled one asset at -1.9%, which is the round-trip cost and
    # nothing else). Every cycle that is admitted as the day's read leaves a
    # marker row; a first version keyed on open/settled rows instead, which
    # exist only when something CHANGED, so on an ordinary flat day the guard
    # never armed (pre-push audit, 2026-09-06). Later runs on the same day
    # read the ledger and write nothing.
    day = _day(now)
    if any(r.get("kind") == "read" and r.get("day") == day for r in rows):
        return summary(path, min_signals=min_signals)
    if not positions:
        # A cycle that read nothing (venue down, no credential) has not read
        # the day. Do not claim it; a later corrected run may.
        return summary(path, min_signals=min_signals)
    _append({"kind": "read", "day": day, "at": now, "n": len(positions)}, path)
    open_calls = _open_calls(rows)
    for p in positions:
        sym, px, regime = p.get("sym"), p.get("px"), p.get("regime")
        if not sym or not px or regime not in ("UP", "DOWN"):
            continue                       # n/a regimes (too few bars) are not calls
        cur = open_calls.get(sym)
        if cur is None:
            _append({"kind": "open", "open_id": f"{sym}:{now}", "sym": sym,
                     "regime": regime, "entry": float(px), "s200": p.get("s200"),
                     "sealed_at": now}, path)
            continue
        if cur["regime"] == regime:
            continue                       # the call stands; nothing to score yet
        side = 1 if cur["regime"] == "UP" else -1
        entry = float(cur["entry"])
        gross = side * (float(px) - entry) / entry if entry else 0.0
        ret = gross - cost_bps / 10_000.0
        _append({"kind": "settled", "open_id": cur["open_id"], "sym": sym,
                 "regime": cur["regime"], "entry": entry, "exit": float(px),
                 "sealed_at": cur["sealed_at"], "settled_at": now,
                 "held_days": round((now - cur["sealed_at"]) / 86400, 1),
                 "side": side, "ret_gross": round(gross, 6),
                 "ret_after_costs": round(ret, 6)}, path)
        _append({"kind": "open", "open_id": f"{sym}:{now}", "sym": sym,
                 "regime": regime, "entry": float(px), "s200": p.get("s200"),
                 "sealed_at": now}, path)
    return summary(path, min_signals=min_signals)


def _initialisation_ids(rows):
    """open_ids that NO REGIME FLIP created -- the first call seen per symbol.

    WHY THESE ARE NOT SIGNALS. Every other call is opened at a flip, so its
    entry sits at the 200-day boundary by construction. The first call for a
    symbol is opened at whatever regime happens to hold the first time the
    symbol is read, at whatever price it happens to sit. ADA's opened at
    0.858816 against a 200-day line of 0.746721 -- 15% ABOVE the line -- and
    was then exited at the boundary, surrendering the whole descent as
    arithmetic rather than as market direction.

    The exit has a condition. The entry does not. So whichever side is entered
    far from the line gives that distance up, and it measures the ledger's
    start, not the rule.

    THE CRITERION NEVER LOOKS AT THE RETURN. It is read off provenance -- was
    this call created by a flip? -- which is what separates a principled
    exclusion from selecting on the outcome. That mattered here, because all
    ten of these lost, and a rule that drops ten losers has to justify itself
    on something other than the fact that they lost.

    MEASURED 2026-09-17, and they are genuinely a different population, not a
    carve: Welch t = -4.21, df = 12. Initialisations mean -17.190%;
    flip-created calls mean -2.792%.

    AND IT COSTS. Excluding them takes the live gate from 5 settled signals to
    2, of the 30 required. It moves the threshold further away, never closer.
    That is the only reason a change touching the gate could be made at all:
    the operator green-lit it as a statistical correction, and a correction
    that DELAYS money cannot be a number improved to unlock it.
    """
    first, seen = set(), set()
    for r in rows:
        if r.get("kind") == "open" and r.get("sym") and r["sym"] not in seen:
            seen.add(r["sym"])
            first.add(r.get("open_id"))
    return first


def summary(path=LEDGER, min_signals=MIN_SIGNALS, max_p=MAX_P):
    rows, damaged = _scan(path)
    init = _initialisation_ids(rows)
    # ONE CALL IS ONE SIGNAL (A601). Two cycles at once could both settle a call, and it counted twice towards the 30.
    # The first settlement stands.
    once = {}
    for r in rows:
        if r.get("kind") == "settled":
            once.setdefault(r.get("open_id"), r)
    all_settled = list(once.values())
    settled = [r for r in all_settled if r.get("open_id") not in init]
    excluded = len(all_settled) - len(settled)
    open_calls = _open_calls(rows)
    out = {"open": len(open_calls), "settled": len(settled), "wins": 0,
           "mean_after_costs": None, "p_value": None,
           "min_signals": min_signals, "max_p": max_p,
           # BOTH NUMBERS STAY READABLE. A correction that leaves only the
           # flattering figure behind is the thing this ledger exists to
           # prevent, and the excluded rows are named, not quietly dropped.
           "settled_including_initialisations": len(all_settled),
           "initialisations_excluded": excluded,
           "clears": False, "why": ""}
    if damaged:
        out["why"] = (f"{damaged} line(s) of {path} cannot be read, so the record is not known "
                      f"-- repair the file; {len(settled)} settled signals are readable")
        return out
    if not settled:
        out["why"] = (f"0 settled signals, need {min_signals}; "
                      f"{len(open_calls)} open calls waiting for a regime flip")
        return out
    rets = [r["ret_after_costs"] for r in settled]
    n = len(rets)
    wins = sum(1 for r in rets if r > 0)
    mean = statistics.fmean(rets)
    # Under the null every call is a coin flip; how often does luck alone
    # produce at least this many wins? Same correction as signal_watch.py and
    # the walk-forward study.
    p_val = sum(math.comb(n, k) for k in range(wins, n + 1)) / (2 ** n)
    out.update({"wins": wins, "mean_after_costs": round(mean, 6),
                "p_value": round(p_val, 4)})
    if n < min_signals:
        out["why"] = (f"{n} settled signals, need {min_signals} "
                      f"({wins}/{n} wins, mean {mean:+.2%} after costs, p={p_val:.3f})")
    elif mean <= 0:
        out["why"] = (f"{n} settled signals but mean return {mean:+.2%} after costs "
                      f"-- on real money this loses")
    elif p_val > max_p:
        out["why"] = (f"{n} settled signals, {wins} wins, p={p_val:.3f} > {max_p} "
                      f"-- not distinguishable from luck")
    else:
        out["clears"] = True
        out["why"] = (f"{n} settled signals, {wins} wins, mean {mean:+.2%} after "
                      f"costs, p={p_val:.3f} -- survives the significance test")
    return out


def main():
    s = summary()
    print("=" * 68)
    print(f"RULE 5 -- 200d regime calls, sealed before outcome, scored on flips")
    print("=" * 68)
    print(f"  ledger        : {LEDGER}")
    print(f"  open calls    : {s['open']}")
    print(f"  settled       : {s['settled']}  (need {s['min_signals']})")
    if s["settled"]:
        print(f"  wins          : {s['wins']}/{s['settled']}")
        print(f"  mean return   : {s['mean_after_costs']:+.3%} per call after "
              f"{COST_BPS} bps round trip")
        print(f"  p-value       : {s['p_value']:.3f}  (need <= {s['max_p']})")
    print(f"  CLEARS        : {'YES' if s['clears'] else 'no'} -- {s['why']}")
    print("=" * 68)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
