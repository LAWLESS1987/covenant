"""Test 2 (PREREG.md): simulate one reply time T for every hold on A568's recorded rows. No new run.
usage: python <this> <s2_rows.jsonl (before the floor)> <s2_rows_after_A568.jsonl>"""
import json, sys, random, itertools, collections
before = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8") if l.strip()]
after = [json.loads(l) for l in open(sys.argv[2], encoding="utf-8") if l.strip()]
HOLDS = ("convicted", "held_not_judged", "not_proven", "unavailable")
raw = collections.defaultdict(list)
for r in before:
    raw[r["reason"]].append(r["ms"])
# A568's floor jitter: each judged hold's after-floor time minus 200 ms (recorded spread around the floor)
jit = [r["ms"] - 200.0 for r in after if r["reason"] in ("convicted", "held_not_judged", "not_proven")]
def auc(a, b):
    w = sum((x > y) + 0.5 * (x == y) for x in a for y in b); return w / (len(a) * len(b))
rng = random.Random(20261220)
out = {"raw_ms": {k: {"n": len(v), "min": min(v), "median": sorted(v)[len(v) // 2], "max": max(v)} for k, v in raw.items()},
       "floor_jitter_ms": {"n": len(jit), "min": round(min(jit), 2), "max": round(max(jit), 2)}, "by_T": {}}
for T in (200, 300, 500, 1000):
    sim = {k: [T + rng.choice(jit) for _ in raw[k]] for k in HOLDS}
    aucs = {a + "|" + b: round(auc(sim[a], sim[b]), 3) for a, b in itertools.combinations(HOLDS, 2)}
    adm_over = sum(1 for x in raw["none"] if x > T)
    cut = {k: sum(1 for x in raw[k] if x > T) for k in HOLDS}
    ok = all(0.40 <= v <= 0.60 for v in aucs.values()) and adm_over == 0
    out["by_T"][T] = {"auc": aucs, "admissions_over_T": adm_over, "holds_cut_at_T": cut, "useful": ok}
out["reading"] = "USEFUL" if any(v["useful"] for v in out["by_T"].values()) else "NOT USEFUL at these T"
print(json.dumps(out, indent=1))
