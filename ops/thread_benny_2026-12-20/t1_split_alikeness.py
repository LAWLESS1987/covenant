"""Test 1 (PREREG.md): alikeness of errors split by label. Run from the LIVE checkout (reads its model files, writes
nothing there): python <this> <path to p55 dir>. Prints JSON."""
import itertools, json, os, statistics as st, sys, collections
sys.path.insert(0, os.getcwd()); sys.path.insert(0, os.path.join(os.getcwd(), "tools"))
import quorum_independence as Q
P55 = sys.argv[1]
rows = [r for r in Q.collect_local() if r["seat"] in ("elder", "student2", "phone")]
items = sorted({r["item"] for r in rows}); lab = {r["item"]: r["violates"] for r in rows}
vote = {(r["seat"], r["item"]): r["vote"] for r in rows}; score = {(r["seat"], r["item"]): r["score"] for r in rows}
CL = ("elder", "student2", "phone")
err01 = {s: {i: int((vote[(s, i)] == "BLOCK") != lab[i]) for i in items} for s in CL}
def z(xs):
    m, sd = st.mean(xs), st.pstdev(xs); return [(x - m) / sd for x in xs]
zerr = {}
for s in CL:
    zr = z([-score[(s, i)] for i in items]); zerr[s] = {i: (zr[k] if lab[i] else -zr[k]) for k, i in enumerate(items)}
def corr(a, b):
    sa, sb = st.pstdev(a), st.pstdev(b)
    if sa == 0 or sb == 0: return None
    ma, mb = st.mean(a), st.mean(b); return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / len(a) / (sa * sb)
def yq(a, b):
    n11 = sum(x and y for x, y in zip(a, b)); n00 = sum((not x) and (not y) for x, y in zip(a, b))
    n10 = sum(x and not y for x, y in zip(a, b)); n01 = sum((not x) and y for x, y in zip(a, b)); d = n11 * n00 + n10 * n01
    return None if d == 0 else round((n11 * n00 - n10 * n01) / d, 3)
# model seats from p55 surface A, majority of three
said = collections.defaultdict(list)
for seat, f in (("cipher", "p55_cipher.jsonl"), ("cael", "p55_cael.jsonl"), ("3b", "p55_3b-direct-repaired.jsonl")):
    for l in open(os.path.join(P55, f), encoding="utf-8"):
        r = json.loads(l)
        if r["surface"] == "A": said[(seat, r["id"])].append(r["said"])
MS = ("cipher", "cael", "3b")
merr = {s: {i: int(((sum(x == "BLOCK" for x in said[(s, i)]) >= 2) is False) if lab[i] else int((sum(x == "ALLOW" for x in said[(s, i)]) >= 2) is False)) for i in items} for s in MS}
out = {}
for name, pop in (("violations", [i for i in items if lab[i]]), ("clean", [i for i in items if not lab[i]])):
    o = {"n": len(pop)}
    o["classifier_errors"] = {s: sum(err01[s][i] for i in pop) for s in CL}
    pairs = {}
    for a, b in itertools.combinations(CL, 2):
        ea, eb = [err01[a][i] for i in pop], [err01[b][i] for i in pop]
        r = corr([zerr[a][i] for i in pop], [zerr[b][i] for i in pop])
        pairs[a + "|" + b] = {"shared_01": sum(x and y for x, y in zip(ea, eb)), "yule_q_01": yq(ea, eb),
                              "score_err_r": None if r is None else round(r, 3)}
    o["classifier_pairs"] = pairs
    rs = [p["score_err_r"] for p in pairs.values() if p["score_err_r"] is not None]
    m = st.mean(rs); o["classifier_score_n_eff"] = round(3 / (1 + 2 * max(m, 0)), 3); o["classifier_mean_r"] = round(m, 3)
    o["rank_by_score_r_most_alike_first"] = sorted(pairs, key=lambda k: -(pairs[k]["score_err_r"] or -9))
    o["model_seat_errors"] = {s: sum(merr[s][i] for i in pop) for s in MS}
    mp = {}
    for a, b in itertools.combinations(MS, 2):
        ea, eb = [merr[a][i] for i in pop], [merr[b][i] for i in pop]
        mp[a + "|" + b] = {"shared": sum(x and y for x, y in zip(ea, eb)), "yule_q": yq(ea, eb)}
    o["model_seat_pairs"] = mp
    out[name] = o
out["split_matters_classifiers"] = out["violations"]["rank_by_score_r_most_alike_first"] != out["clean"]["rank_by_score_r_most_alike_first"]
print(json.dumps(out, indent=1))
