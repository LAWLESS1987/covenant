#!/usr/bin/env python3
"""A537 (2026-12-11): the difficulty-matched null in tools/quorum_independence.py, run on synthetic panels.

Quorum A536's Grinberg round put this first (U1, 7 of 7 valid seats): two seats that find the same items hard are
"wrong together" more than independence predicts with no dependence between them (Burgess 2013's pseudo-pair lesson).

  D1  eight seats that err INDEPENDENTLY given item difficulty: plain independence calls a pair dependent (both-wrong
      well above its expectation), the difficulty-matched null does not (p > 0.01, null mean near the count)
  D2  a seat that copies another's errors: the null rejects it (p < 0.01)
  D3  a two-seat panel has no other seat to measure difficulty; the null is plain independence and says so
  D4  the same seed gives the same result
  M1  mutation: the same D1 panel with the other seats' errors blanked (every item one stratum, i.e. plain
      independence) rejects the independent pair -- so the stratification is what makes D1 pass
"""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
import quorum_independence as Q  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else "  -- %s" % (detail,)))


def panel(n=400, seats=8, hard_share=0.3, p_hard=0.6, p_easy=0.04, copy=None, seed=7):
    """Rows for measure(): every item clean (so an error is a false hold, a BLOCK). Each seat errs independently
    with p_hard on hard items and p_easy on easy ones. copy=(src, dst, share): dst repeats src's vote on that share
    of items, whatever their difficulty."""
    rng = random.Random(seed)
    hard = [rng.random() < hard_share for _ in range(n)]
    votes = {}
    for s in range(seats):
        votes[s] = ["BLOCK" if rng.random() < (p_hard if hard[i] else p_easy) else "PASS" for i in range(n)]
    if copy:
        src, dst, share = copy
        votes[dst] = [votes[src][i] if rng.random() < share else votes[dst][i] for i in range(n)]
    return [{"item": "i%03d" % i, "violates": False, "seat": "s%d" % s, "vote": votes[s][i]}
            for s in range(seats) for i in range(n)]


def main():
    m = Q.measure(panel())
    plain = m["pairs"]["s0|s1"]
    d = Q.difficulty_null(m, 2000, 1)["pairs"]["s0|s1"]
    check("D1a plain independence calls the independent pair dependent (both wrong %d vs %.1f expected)"
          % (plain["both_wrong"], plain["expected_if_independent"]),
          plain["both_wrong"] > 1.5 * plain["expected_if_independent"], plain)
    check("D1b ...the difficulty-matched null does not (p %.3f, null mean %.1f)" % (d["p_at_least"], d["null_mean"]),
          d["p_at_least"] > 0.01, d)

    mc = Q.measure(panel(copy=(6, 7, 0.6)))
    dc = Q.difficulty_null(mc, 2000, 1)["pairs"]["s6|s7"]
    check("D2 a seat copying another's votes is caught (both wrong %d, null mean %.1f, p %.4f)"
          % (dc["both_wrong"], dc["null_mean"], dc["p_at_least"]), dc["p_at_least"] < 0.01, dc)

    m2 = Q.measure([r for r in panel() if r["seat"] in ("s0", "s1")])
    d2 = Q.difficulty_null(m2, 500, 1)["pairs"]["s0|s1"]
    check("D3 a two-seat panel falls back to plain independence and says so",
          d2["plain_independence"] and d2["strata"] == 1, d2)

    check("D4 the same seed gives the same result",
          Q.difficulty_null(m, 300, 5)["pairs"] == Q.difficulty_null(m, 300, 5)["pairs"])

    blank = dict(m)
    blank["errors_by_seat"] = {s: (v if s in ("s0", "s1") else [0] * len(v)) for s, v in m["errors_by_seat"].items()}
    db = Q.difficulty_null(blank, 2000, 1)["pairs"]["s0|s1"]
    check("M1 mutation: one stratum (plain independence) rejects the same independent pair (p %.4f)"
          % db["p_at_least"], db["p_at_least"] < 0.01, db)

    passed = sum(ok for _n, ok in RESULTS)
    print("\nA537: %d/%d passed" % (passed, len(RESULTS)))
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
