#!/usr/bin/env python3
"""SF1 (A596): the pure-Python isolation forest finds what was planted, and the pre-registered analysis counts it right.

Made-up data with a known answer, in a temp folder. The collected week is never read here.

    python test_sf1_shadow_iforest.py
"""
import json
import os
import random
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
import shadow_iforest as F           # noqa: E402

RESULTS = []


def check(label, ok, detail=""):
    RESULTS.append(bool(ok))
    print("%s  %s%s" % ("ok  " if ok else "FAIL", label, "" if ok else "  " + str(detail)[:300]), flush=True)


def main():
    rng = random.Random(7)
    normal = [[rng.gauss(0, 1) for _ in range(6)] for _ in range(1200)]
    far = [[rng.gauss(0, 1) for _ in range(6)] for _ in range(20)]
    for i, row in enumerate(far):
        row[i % 6] += 9.0
        row[(i + 1) % 6] -= 9.0
        row[(i + 2) % 6] += 9.0
    f = F.Forest(normal, seed=0)
    cut = F.threshold([f.score(x) for x in normal])
    found = sum(f.score(x) > cut for x in far)
    fresh = [[rng.gauss(0, 1) for _ in range(6)] for _ in range(1200)]
    wrong = sum(f.score(x) > cut for x in fresh)
    check("F1 all 20 planted outliers (far out in three of six features) score beyond the training limit", found == 20, found)
    one, wild = [0.0] * 6, [0.0] * 6
    one[2], wild[2] = 9.0, 9.0e6
    alone = sum(f.score([9.0 if j == k else x for j, x in enumerate(row)]) > cut for k in range(6) for row in fresh[:50])
    check("F1b its blind side, measured: past the training range, how far makes no difference, and one feature alone is mostly missed",
          f.score(one) == f.score(wild) and alone < 150, (f.score(one), f.score(wild), alone))
    check("F2 of 1,200 ordinary samples about 1 in 100 does (4 to 30), as the method builds in", 4 <= wrong <= 30, wrong)
    lowest, ordinary = min(f.score(x) for x in far), sorted(f.score(x) for x in fresh)[600]
    check("F3 every planted outlier scores above the typical ordinary sample", lowest > ordinary, (lowest, ordinary))
    check("F4 the same seed gives the same scores, another seed does not",
          F.Forest(normal, seed=0).score(far[0]) == f.score(far[0]) != F.Forest(normal, seed=1).score(far[0]))
    check("F5 the limit leaves exactly 1 in 100 training scores beyond it", sum(s > F.threshold(range(1000)) for s in range(1000)) == 10)
    check("F6 average path lengths are the published ones", F.average_path(1) == 0 and F.average_path(2) == 1 and abs(F.average_path(256) - 10.2448) < 0.001, F.average_path(256))

    # ---- the plan on a made-up week: node A has five planted samples in the test days, node B is only in the first half
    root = tempfile.mkdtemp(prefix="sf1_")
    logs = os.path.join(root, "logs")
    os.makedirs(logs)
    t0 = 1796600000.0
    planted, spikes = [], []
    with open(os.path.join(root, "samples-2026-12-07.jsonl"), "w", encoding="utf-8") as fh:
        for i in range(7 * 288):
            t = t0 + 300 * i
            feats = {"/health/x": rng.gauss(10, 1), "/health/y": rng.gauss(5, 1), "/health/always": 3.0}
            if i % 2:
                feats["/health/half"] = 1.0 * i                       # in half the samples: not a feature
            if i % 400 == 17:
                del feats["/health/y"]                                 # a hole: counted, never filled in
            feats["/health/heard/peer_h00c0ffee_5001"] = rng.gauss(30, 3)
            k = i - 5 * 288
            if k > 0 and k % 100 == 50:
                feats["/health/x"], feats["/health/y"] = 60.0, -40.0
                feats["/health/heard/peer_h00c0ffee_5001"] = 900.0
                planted.append(t)
            spike = k > 0 and k % 200 == 50 or k == 3
            spikes += [t] * spike
            row = {"kind": "node", "node": "A", "ts": t, "features": feats, "spike_detected": bool(spike),
                   "latency_ms": {"/health": rng.gauss(20, 2), "/anomalies": rng.gauss(9, 1), "/mycelium": rng.gauss(9, 1)}}
            fh.write(json.dumps(row) + "\n")
            if i < 100:
                fh.write(json.dumps(dict(row, node="B")) + "\n")
            fh.write(json.dumps({"kind": "walk", "ts": t}) + "\n")
    stamp = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))     # noqa: E731
    with open(os.path.join(logs, "watchdog.log.1"), "w", encoding="utf-8") as fh:
        fh.write("%s ALERT before the test days\n%s ALERT near a planted one\n%s INFO  not an alert\n"
                 % (stamp(t0 + 60), stamp(planted[0] + 120), stamp(planted[1])))
    r = F.analyse(root, logs, seeds=(0, 1), say=lambda *a: None)
    a = r["nodes"]["A"]
    check("F7 a constant is not a feature, a leaf in half the samples is not, the three latencies are",
          a["features_used"] == 6 and a["constants_dropped"] == 1, a)
    check("F8 samples with a hole are counted apart in both halves", a["train_missing_a_feature"] == 4 and a["test_missing_a_feature"] == 1, a)
    check("F9 the split is five days after the first sample", r["split"] == stamp(t0 + 5 * 86400) and a["train"] == 1440 and a["test"] == 576, r["split"])
    check("F10 all planted samples are flagged, and few others", len(planted) <= a["flagged"] <= len(planted) + 25, (len(planted), a["flagged"]))
    check("F11 the four groups add up, and the planted samples that also spiked are in the first",
          a["flag_and_spike"] == 3 and a["flag_and_spike"] + a["spike_only"] == len(spikes)
          and a["flag_and_spike"] + a["flag_only"] == a["flagged"]
          and a["flag_and_spike"] + a["flag_only"] + a["spike_only"] + a["neither"] == a["test_scored"], (a, len(spikes)))
    check("F12 what stood out is what was planted", set(list(a["stood_out_most"])[:3]) == {"/health/x", "/health/y", "/health/heard/(a peer)"}, a["stood_out_most"])
    check("F12b no result carries the hash of an address", "00c0ffee" not in json.dumps(r))
    check("F13 only alert lines of the test days count, near a flag or not", r["watchdog_alert_lines"]["in_the_test_days"] == 1
          and r["watchdog_alert_lines"]["within_5_min_of_a_flag"] == 1, r["watchdog_alert_lines"])
    check("F14 a node with no test samples is reported, not analysed", "why" in r["nodes"]["B"] and r["nodes"]["B"]["test"] == 0, r["nodes"]["B"])
    print("SF1: %d/%d passed" % (sum(RESULTS), len(RESULTS)))
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
