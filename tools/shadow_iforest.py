#!/usr/bin/env python3
"""The analysis pre-registered in docs/SHADOW_IFOREST.md, run once on the collected week. READ-ONLY, wired to nothing.

    python tools/shadow_iforest.py --data DIR --logs DIR --out result.json

Reads the collector's samples-*.jsonl and the watchdog's log (levels and times only, never its text), writes one JSON
file of counts, node letters and feature names (a peer named inside one is written "(a peer)"). Standard library only,
the second of the plan's two routes: nothing to download, and it runs wherever Python does.

WHAT THE PLAN FIXED: one forest per node; the numeric leaves in at least 95% of that node's training samples plus the
three latencies; training constants dropped; a sample missing a feature counted on its own, never filled in; the first
five days train, the rest tests; a flag is a score beyond the 1st percentile of that node's training scores.
WHAT IT LEFT OPEN, chosen here before the first run on the real data: 100 trees of 256 samples (the published
defaults), seed 0. Four more seeds are reported beside it for steadiness, and never replace it.
"""
from __future__ import annotations

import argparse
import calendar
import glob
import json
import math
import os
import random
import re
import statistics
import sys
import time
from collections import Counter, defaultdict

DAY = 86400.0
TRAIN_DAYS = 5
PRESENT_IN = 0.95
QUANTILE = 0.01
TREES, PSI = 100, 256
SEEDS = (0, 1, 2, 3, 4)          # the first is the result
NEAR_S = 300                     # "within 5 minutes"
PEER = re.compile(r"peer_h[0-9a-f]{8}(_\d+)?")   # the collector's short hash of an address: undone by trying every address
ALERT = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)Z ALERT\b")


# ------------------------------------------------------------------ the forest --
def average_path(n):
    """The mean depth of an unsuccessful search in a tree of n points (Liu, Ting, Zhou 2008)."""
    if n <= 1:
        return 0.0
    if n == 2:
        return 1.0
    return 2.0 * (math.log(n - 1) + 0.5772156649015329) - 2.0 * (n - 1) / n


def grow(rows, rng, limit, depth=0):
    if depth >= limit or len(rows) <= 1:
        return len(rows)
    order = list(range(len(rows[0])))
    rng.shuffle(order)
    for j in order:                               # a random feature among those that still vary here
        lo, hi = min(r[j] for r in rows), max(r[j] for r in rows)
        if lo < hi:
            cut = rng.uniform(lo, hi)
            left = [r for r in rows if r[j] < cut]
            right = [r for r in rows if r[j] >= cut]
            if left and right:
                return j, cut, grow(left, rng, limit, depth + 1), grow(right, rng, limit, depth + 1)
    return len(rows)


class Forest:
    def __init__(self, rows, trees=TREES, psi=PSI, seed=0):
        rng = random.Random(seed)
        self.n = min(psi, len(rows))
        limit = max(1, math.ceil(math.log2(max(2, self.n))))
        self.trees = [grow(rng.sample(rows, self.n), rng, limit) for _ in range(trees)]

    def score(self, row):
        """0..1, higher is easier to isolate. (scikit-learn's score_samples is the negative of this.)"""
        total = 0.0
        for t in self.trees:
            depth = 0
            while isinstance(t, tuple):
                t = t[2] if row[t[0]] < t[1] else t[3]
                depth += 1
            total += depth + average_path(t)
        return 2.0 ** (-(total / len(self.trees)) / average_path(self.n))


def threshold(train_scores):
    """The training score only QUANTILE of the training scores lie beyond."""
    s = sorted(train_scores)
    return s[max(0, math.ceil((1.0 - QUANTILE) * len(s)) - 1)]


# ------------------------------------------------------------------- the plan --
def load(data_dir):
    nodes, walks = defaultdict(list), 0
    for path in sorted(glob.glob(os.path.join(data_dir, "samples-*.jsonl"))):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                r = json.loads(line)
                if r.get("kind") == "walk":
                    walks += 1
                    continue
                v = {k: float(x) for k, x in r["features"].items()}
                v.update({"latency" + k: float(x) for k, x in r["latency_ms"].items()})
                nodes[r["node"]].append((float(r["ts"]), v, bool(r.get("spike_detected"))))
    for rows in nodes.values():
        rows.sort(key=lambda r: r[0])
    return dict(nodes), walks


def alert_times(log_dir, since, until):
    out = []
    for path in glob.glob(os.path.join(log_dir, "watchdog.log*")) + glob.glob(os.path.join(log_dir, "archive", "watchdog.log.*")):
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                m = ALERT.match(line)
                if m:
                    t = calendar.timegm(time.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S"))
                    if since <= t <= until:
                        out.append(t)
    return sorted(out)


def analyse_node(rows, split, seeds=SEEDS):
    train, test = [r for r in rows if r[0] < split], [r for r in rows if r[0] >= split]
    if not train or not test:
        return {"train": len(train), "test": len(test), "why": "no samples in one of the halves"}, []
    seen = Counter(k for _, v, _ in train for k in v)
    names = sorted(k for k, n in seen.items() if n >= PRESENT_IN * len(train) or k.startswith("latency/"))
    whole = [r for r in train if all(k in r[1] for k in names)]
    constant = [k for k in names if len({r[1][k] for r in whole}) <= 1]
    names = [k for k in names if k not in set(constant)]
    tested = [r for r in test if all(k in r[1] for k in names)]
    x_train = [[r[1][k] for k in names] for r in whole]
    x_test = [[r[1][k] for k in names] for r in tested]
    flags, counts = [], []
    for i, seed in enumerate(seeds):
        f = Forest(x_train, seed=seed)
        cut = threshold([f.score(x) for x in x_train])
        hit = [n for n, x in enumerate(x_test) if f.score(x) > cut]
        counts.append(len(hit))
        if i == 0:
            flags = hit
    middle = [statistics.median(c) for c in zip(*x_train)]
    spread = []
    for c in zip(*x_train):
        s = sorted(c)
        iqr = s[(3 * len(s)) // 4] - s[len(s) // 4]
        spread.append(iqr or (s[-1] - s[0]))
    low, high = [min(c) for c in zip(*x_train)], [max(c) for c in zip(*x_train)]
    top, outside = Counter(), 0
    for n in flags:
        far = sorted(((abs(v - m) / s, j) for j, (v, m, s) in enumerate(zip(x_test[n], middle, spread))), reverse=True)[:3]
        top.update({PEER.sub("(a peer)", names[j]) for d, j in far if d > 0})
        outside += any(not low[j] <= x_test[n][j] <= high[j] for j in range(len(names)))
    hit = set(flags)
    spikes = {n for n, r in enumerate(tested) if r[2]}
    result = {
        "train": len(train), "train_used": len(whole), "train_missing_a_feature": len(train) - len(whole),
        "test": len(test), "test_scored": len(tested), "test_missing_a_feature": len(test) - len(tested),
        "features_used": len(names), "constants_dropped": len(constant),
        "flagged": len(flags), "flagged_share": round(len(flags) / len(tested), 4) if tested else None,
        "flagged_by_seed": dict(zip(map(str, seeds), counts)),
        "flag_and_spike": len(hit & spikes), "flag_only": len(hit - spikes), "spike_only": len(spikes - hit),
        "neither": len(tested) - len(hit | spikes),
        "spike_among_train": sum(r[2] for r in whole),
        "stood_out_most": dict(top.most_common(8)),
        "not_in_the_plan": {"flags_with_a_value_never_seen_in_training": outside},
    }
    return result, [tested[n][0] for n in flags]


def analyse(data_dir, log_dir, seeds=SEEDS, say=print):
    nodes, walks = load(data_dir)
    first, last = min(r[0][0] for r in nodes.values()), max(r[-1][0] for r in nodes.values())
    split = first + TRAIN_DAYS * DAY
    utc = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))                        # noqa: E731
    out = {"plan": "docs/SHADOW_IFOREST.md", "first": utc(first), "split": utc(split), "last": utc(last), "walks": walks,
           "trees": TREES, "samples_per_tree": PSI, "seed": seeds[0], "nodes": {}}
    flagged = []
    for name in sorted(nodes):
        out["nodes"][name], at = analyse_node(nodes[name], split, seeds)
        flagged += at
        say(name, json.dumps(out["nodes"][name]))
    alerts = alert_times(log_dir, split, last)
    moments = sorted({r[0] for rows in nodes.values() for r in rows if r[0] >= split})
    marks = sorted(set(flagged))
    near = sum(any(abs(t - f) <= NEAR_S for f in marks) for t in alerts)
    grid = [split + 60 * i for i in range(int((last - split) // 60) + 1)]
    out["watchdog_alert_lines"] = {
        "in_the_test_days": len(alerts), "within_5_min_of_a_flag": near, "not": len(alerts) - near,
        "not_in_the_plan": {"share_of_the_test_time_within_5_min_of_a_flag":
                            round(sum(any(abs(t - f) <= NEAR_S for f in marks) for t in grid) / len(grid), 4)}}
    out["moments"] = {"tested": len(moments), "with_a_flag_on_any_node": len(marks)}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", default=os.path.join(os.path.expanduser("~"), "shadow-iforest-data"))
    ap.add_argument("--logs", required=True, help="the folder holding watchdog.log and its slots; only read")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    result = analyse(a.data, a.logs)
    with open(a.out, "x", encoding="utf-8", newline="\n") as fh:
        json.dump(result, fh, indent=1, sort_keys=True)
        fh.write("\n")
    print(json.dumps(result["watchdog_alert_lines"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
