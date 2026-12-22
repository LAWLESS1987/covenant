#!/usr/bin/env python3
"""A538 (2026-12-12): calibrate_null in tools/quorum_independence.py, on synthetic panels with known answers.

The A537 difficulty-matched null gives false positives (25% at p < .05 on its own 8-seat test shape). A538 measures
that rate for the panel being read, by simulation with coupling set to zero (Burgess 2013's method), and reports a
calibrated p beside each real one. This file checks the calibration against ground truth it does not get to see.

  C1  five independent seats: the chance rate calibration ESTIMATES from one panel is close to the rate MEASURED
      directly over 30 independent panels of that shape (within 0.15)
  C2  a seat copying another's votes is still caught after calibration (calibrated p at the simulation's floor)
  C3  ...and an independent pair on that same panel is not (calibrated p > 0.05)
  C4  fewer than three voting seats: refused, with the reason
  C5  the same seed gives the same result
  C6  a limit, measured: at eight seats the estimated chance rate for RAW p overstates the directly measured one
      (fitted difficulty includes noise); the gap is printed. This is about raw p only. How often the FINAL
      calibrated p is small on independent panels is measured in ops/quorum_a538_calibration_2026-12-12/
  Z1  a null with no spread: a deficit gets a NEGATIVE z (the first form gave +infinity), zero stays zero, an
      excess is positive, and the result is strict JSON
  Z2  the z that is ranked is computed with the simulations' own shuffle count, whatever `real` was computed with
  V1  no simulated panels, or no shuffles: refused
  V2  the CLI refuses --calibrate-null without --difficulty-null with a usage error, not a traceback
(Z1, Z2, V1, V2 are from Codex's review of the first form, 2026-12-12.)
  M1  mutation: ranking the simulated panels by p (which stops at 1/(shuffles+1)) instead of by z cannot separate
      the copier from chance -- so calibrating on z is what makes C2 pass
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
sys.path.insert(0, HERE)
import quorum_independence as Q  # noqa: E402
from test_a537_difficulty_null import panel  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else "  -- %s" % (detail,)))


def direct_rate(seats, panels=30, n=200, perms=200):
    """The null's false-positive rate at p < .05 measured the direct way: many panels, each independent by
    construction, each from its own seed."""
    hit = total = 0
    for sd in range(panels):
        d = Q.difficulty_null(Q.measure(panel(n=n, seats=seats, seed=100 + sd)), perms, sd)["pairs"]
        for v in d.values():
            total += 1
            hit += v["p_at_least"] < 0.05
    return hit / total


def main():
    m5 = Q.measure(panel(n=200, seats=5, seed=7))
    c5 = Q.calibrate_null(m5, 60, 150, 1)
    d5 = direct_rate(5)
    check("C1 five independent seats: estimated chance rate %.2f, measured directly %.2f (within 0.15)"
          % (c5["false_positive_rate_all_pairs"], d5), abs(c5["false_positive_rate_all_pairs"] - d5) <= 0.15, (c5, d5))

    mc = Q.measure(panel(n=200, seats=5, copy=(3, 4, 0.6), seed=7))
    cc = Q.calibrate_null(mc, 60, 150, 1)
    cop, ind = cc["pairs"]["s3|s4"], cc["pairs"]["s0|s1"]
    check("C2 a copier is caught after calibration (z %.1f, calibrated p %.4f, floor %.4f)"
          % (cop["z"], cop["calibrated_p"], cc["calibrated_p_floor"]),
          cop["calibrated_p"] <= 2 * cc["calibrated_p_floor"] and cop["z"] > 4, cop)
    check("C3 an independent pair on the same panel is not (calibrated p %.3f)" % ind["calibrated_p"],
          ind["calibrated_p"] > 0.05, ind)

    two = Q.calibrate_null(Q.measure(panel(n=120, seats=2)), 10, 50, 1)
    check("C4 two voting seats: refused, and says why", "fewer than three" in two.get("refused", "") and not two["pairs"],
          two)

    check("C5 the same seed gives the same result", Q.calibrate_null(m5, 20, 80, 3) == Q.calibrate_null(m5, 20, 80, 3))

    c8 = Q.calibrate_null(Q.measure(panel(n=200, seats=8, seed=7)), 40, 150, 1)["false_positive_rate_all_pairs"]
    d8 = direct_rate(8)
    check("C6 eight seats, raw p: the estimated chance rate (%.2f) is not below the measured one (%.2f); it overstates "
          "by %.2f here" % (c8, d8, c8 - d8), c8 >= d8 - 0.05, (c8, d8))

    real_dn = Q.difficulty_null

    def by_p(*a, **k):
        out = real_dn(*a, **k)
        for v in out["pairs"].values():
            v["z"] = -v["p_at_least"]          # the mutant: order panels by p, which has a floor
        return out
    Q.difficulty_null = by_p
    try:
        mut = Q.calibrate_null(mc, 60, 150, 1)["pairs"]["s3|s4"]
    finally:
        Q.difficulty_null = real_dn
    check("M1 mutation: ranked by p, the copier is NOT separable from chance (calibrated p %.3f > 0.05)"
          % mut["calibrated_p"], mut["calibrated_p"] > 0.05, mut)

    def tiny(a, b):
        return {"errors_by_seat": {"a": a, "b": b, "c": [0] * len(a)}, "seats": ["a", "b", "c"], "veto": (),
                "items": len(a)}
    deficit = Q.difficulty_null(tiny([1, 0], [0, 1]), 1, 1)
    zd = deficit["pairs"]["a|b"]
    same = Q.difficulty_null(tiny([1, 1], [1, 1]), 5, 1)["pairs"]["a|b"]
    try:
        json.dumps(deficit, allow_nan=False)
        strict = True
    except ValueError:
        strict = False
    check("Z1 zero spread: a deficit has a negative z (%s), no difference is 0 (%s), and the result is strict JSON"
          % (zd["z"], same["z"]), zd["null_sd"] == 0 and zd["z"] < 0 and same["z"] == 0 and strict, (zd, same))
    excess = None
    for sd in range(40):                       # one shuffle of two items: find a seed where it lands on no overlap
        e = Q.difficulty_null(tiny([1, 0], [1, 0]), 1, sd)["pairs"]["a|b"]
        if e["null_sd"] == 0 and e["null_mean"] < e["both_wrong"]:
            excess = e
            break
    check("Z1 ...and an excess over a spreadless null is positive and finite (z %s)" % (excess or {}).get("z"),
          excess is not None and 0 < excess["z"] < float("inf"), excess)

    big = Q.difficulty_null(mc, 900, 1)
    z_ranked = Q.calibrate_null(mc, 5, 60, 1, real=big)["pairs"]["s3|s4"]
    check("Z2 the ranked z comes from the simulations' shuffle count (60), not from `real`'s (900)",
          z_ranked["z"] == Q.difficulty_null(mc, 60, 1)["pairs"]["s3|s4"]["z"]
          and z_ranked["p_at_least"] == big["pairs"]["s3|s4"]["p_at_least"], z_ranked)

    refused = 0
    for sims, perms in ((0, 10), (10, 0), (-1, 10)):
        try:
            Q.calibrate_null(m5, sims, perms, 1)
        except ValueError:
            refused += 1
    check("V1 nonpositive simulation or shuffle counts are refused (3 of 3)", refused == 3, refused)

    cli = subprocess.run([sys.executable, os.path.join(HERE, "tools", "quorum_independence.py"), "local",
                          "--calibrate-null", "5"], capture_output=True, text=True, encoding="utf-8", timeout=120)
    check("V2 the CLI refuses --calibrate-null alone with a usage error (exit 2), no traceback",
          cli.returncode == 2 and "needs --difficulty-null" in cli.stderr and "Traceback" not in cli.stderr,
          (cli.returncode, cli.stderr[-300:]))

    passed = sum(1 for _n, ok in RESULTS if ok)
    print("\nA538: %d/%d passed" % (passed, len(RESULTS)))
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
