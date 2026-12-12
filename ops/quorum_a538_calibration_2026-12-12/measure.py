#!/usr/bin/env python3
"""A538: how often does the FINAL calibrated p fall below .05 on panels that are independent by construction?

Codex's review (2026-12-12): test C6 compares how often RAW p is small; that the calibration overstates that rate on
one shape does not show the final calibrated test is conservative. This measures the thing itself, on fresh panels
(one seed each), for seats with equal error rates and for seats with unequal ones, and its power on a planted copier.

    python ops/quorum_a538_calibration_2026-12-12/measure.py > ops/quorum_a538_calibration_2026-12-12/RESULT.txt
Settings are fixed here before the run: 5 seats, 200 items, 24 panels per condition, 40 simulated panels and 100
shuffles per calibration, alpha .05. The smallest calibrated p this can report is 1/41 = 0.0244.
"""
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools"))
import quorum_independence as Q  # noqa: E402

SEATS, N, PANELS, SIMS, PERMS, ALPHA = 5, 200, 24, 40, 100, 0.05
SCALE = {"equal": [1, 1, 1, 1, 1], "unequal": [0.4, 0.7, 1.0, 1.3, 1.6]}


def panel(seed, scale, copy=None, hard_share=0.3, p_hard=0.5, p_easy=0.04):
    rng = random.Random(seed)
    hard = [rng.random() < hard_share for _ in range(N)]
    votes = {s: ["BLOCK" if rng.random() < min(0.95, scale[s] * (p_hard if hard[i] else p_easy)) else "PASS"
                 for i in range(N)] for s in range(SEATS)}
    if copy:
        src, dst, share = copy
        votes[dst] = [votes[src][i] if rng.random() < share else votes[dst][i] for i in range(N)]
    return [{"item": "i%03d" % i, "violates": False, "seat": "s%d" % s, "vote": votes[s][i]}
            for s in range(SEATS) for i in range(N)]


def main():
    t0 = time.time()
    print("A538 calibration measured directly: %d seats, %d items, %d panels per condition, %d sims x %d shuffles, "
          "alpha %s" % (SEATS, N, PANELS, SIMS, PERMS, ALPHA))
    for name, scale in SCALE.items():
        raw = cal = total = 0
        per_panel = []
        for k in range(PANELS):
            c = Q.calibrate_null(Q.measure(panel(1000 + k, scale)), SIMS, PERMS, k)
            hits = sum(1 for v in c["pairs"].values() if v["calibrated_p"] < ALPHA)
            per_panel.append(hits)
            cal += hits
            raw += sum(1 for v in c["pairs"].values() if v["p_at_least"] < ALPHA)
            total += len(c["pairs"])
        print("independent, %s rates: raw p < .05 in %d of %d pairs (%.1f%%); CALIBRATED p < .05 in %d of %d (%.1f%%); "
              "panels with any calibrated hit: %d of %d; hits per panel %s"
              % (name, raw, total, 100 * raw / total, cal, total, 100 * cal / total,
                 sum(1 for h in per_panel if h), PANELS, per_panel))
    for share in (0.3, 0.6):
        caught = 0
        for k in range(12):
            c = Q.calibrate_null(Q.measure(panel(2000 + k, SCALE["unequal"], copy=(3, 4, share))), SIMS, PERMS, k)
            caught += c["pairs"]["s3|s4"]["calibrated_p"] < ALPHA
        print("planted copier (seat 4 repeats seat 3 on %d%% of items, unequal rates): caught in %d of 12 panels"
              % (100 * share, caught))
    print("seconds: %.0f" % (time.time() - t0))


if __name__ == "__main__":
    main()
