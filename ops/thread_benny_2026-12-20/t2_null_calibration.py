"""POST HOC (added after t2_ceiling_sim.py ran): how often does the pre-registered AUC bar pass when all four hold
classes are drawn from ONE distribution (A568's recorded floor jitter), at the recorded class sizes? 2,000 draws."""
import json, sys, random, itertools
after = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8") if l.strip()]
jit = [r["ms"] - 200.0 for r in after if r["reason"] in ("convicted", "held_not_judged", "not_proven")]
sizes = {"convicted": 90, "held_not_judged": 27, "not_proven": 15, "unavailable": 15}
def auc(a, b): return sum((x > y) + 0.5 * (x == y) for x in a for y in b) / (len(a) * len(b))
rng = random.Random(1); passes = 0; N = 2000
for _ in range(N):
    sim = {k: [rng.choice(jit) for _ in range(n)] for k, n in sizes.items()}
    passes += all(0.40 <= auc(sim[a], sim[b]) <= 0.60 for a, b in itertools.combinations(sizes, 2))
print(json.dumps({"draws": N, "bar_passes_on_identical_classes": passes, "share": round(passes / N, 3)}))
