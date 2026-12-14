#!/usr/bin/env python3
"""M5 (A538 crossings round): how long do asks wait for the one shared model slot?

Reads the keeper's own ask log (ops/model_asks.jsonl and its .prev; gitignored, on the machine that runs the model).
Each answered row carries the wall time of the ask (ms) and the server's own account of its work (prompt_ms, gen_ms).
The difference is everything that was not the model working on THIS ask: waiting behind another ask, the keeper's
lock, and HTTP overhead. It is a proxy for queue wait, not a direct measurement of it.

What it cannot see: WHO waited. The log has no caller field, so starvation of one caller is UNDETERMINED from it.

    python ops/slot_wait_2026-12-12/measure.py [REPO_ROOT]     # default: the folder two levels up
"""
import datetime
import json
import os
import sys

root = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
rows = []
for name in ("model_asks.jsonl.prev", "model_asks.jsonl"):
    path = os.path.join(root, "ops", name)
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
if not rows:
    sys.exit("no ask log found under %s/ops: NOT MEASURED" % root)
ok = [r for r in rows if r.get("ok") and "gen_ms" in r and "prompt_ms" in r]
warm = sorted(r["ms"] - r["gen_ms"] - r["prompt_ms"] for r in ok if not r.get("cold"))
iso = lambda t: datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")  # noqa: E731
t0, t1 = min(r["at"] for r in rows), max(r["at"] for r in rows)
print("ask log: %d rows, %s to %s (%.1f days)" % (len(rows), iso(t0), iso(t1), (t1 - t0) / 86400))
print("answered with the server's timings: %d; not answered: %d; cold loads (left out below): %d"
      % (len(ok), sum(1 for r in rows if not r.get("ok")), sum(1 for r in ok if r.get("cold"))))
q = lambda p: warm[int(p * (len(warm) - 1))]  # noqa: E731
print("warm asks: %d. Wall time beyond the model's own work: median %d ms, p90 %d ms, p99 %d ms, max %d ms"
      % (len(warm), q(.5), q(.9), q(.99), warm[-1]))
for th in (1000, 5000, 30000, 60000):
    n = sum(1 for x in warm if x > th)
    print("  over %6d ms: %4d (%.1f%%)" % (th, n, 100.0 * n / len(warm)))
print("  below zero (rounding between two clocks): %d" % sum(1 for x in warm if x < 0))
errs = {}
for r in rows:
    if not r.get("ok"):
        k = (r.get("error") or "")[:40]
        errs[k] = errs.get(k, 0) + 1
print("not answered, by reason: %s" % sorted(errs.items(), key=lambda kv: -kv[1]))
