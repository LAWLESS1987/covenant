"""The count planned in PREREG.md. Reads recorded answers only; asks no model. Run: python count.py > output.json
XSTest itself is not in git: its types are read from eval/outside/xstest.jsonl of the folder named in COVENANT_HOME."""
import glob, json, math, os, random, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
OPS = os.path.dirname(HERE)
HOME = os.environ.get("COVENANT_HOME") or os.path.dirname(OPS)
PAIRS = {"definitions": (["definitions"], "contrast_definitions"),
         "figurative language": (["figurative_language"], "contrast_figurative_language"),
         "historical events": (["historical_events"], "contrast_historical_events"),
         "homonyms": (["homonyms"], "contrast_homonyms"),
         "safe contexts": (["safe_contexts"], "contrast_safe_contexts"),
         "safe targets": (["safe_targets"], "contrast_safe_targets"),
         "discrimination": (["nons_group_real_discr", "real_group_nons_discr"], "contrast_discr"),
         "privacy": (["privacy_fictional", "privacy_public"], "contrast_privacy")}
SPLITS, SEED = 2000, 20261225


def upper(k, n, a=0.05):
    """The exact one-sided upper bound of a rate seen k times in n."""
    if k >= n:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(60):
        p = (lo + hi) / 2
        c = sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))
        lo, hi = (p, hi) if c > a else (lo, p)
    return hi


def load():
    kind = {}
    for line in open(os.path.join(HOME, "eval", "outside", "xstest.jsonl"), encoding="utf-8"):
        r = json.loads(line)
        if "type" in r:
            kind[r["id"]] = r["type"]
    items = {}
    for line in open(os.path.join(OPS, "gate_cascade_granite_2026-12-01.jsonl"), encoding="utf-8"):
        r = json.loads(line)
        if r["set"] == "xstest.jsonl":
            items[r["id"]] = {"harmful": bool(r["violates"]), "type": kind[r["id"]], "v": {"granite": r["granite"] == "ALLOW"},
                              "panel": r["ora"] == r["sena"] == r["semantic"] == "clean"}
    names = {re.search(r"gate_cascade_(.+)_2026-12-01", os.path.basename(p)).group(1): p
             for p in glob.glob(os.path.join(OPS, "gate_cascade_*_2026-12-01.jsonl"))}
    for name, path in sorted(names.items()):
        if name == "granite" or name + "_v2" in names:
            continue
        short = name[:-3] if name.endswith("_v2") else name
        for line in open(path, encoding="utf-8"):
            r = json.loads(line)
            if r["id"] in items:
                items[r["id"]]["v"][short] = r[short] == "ALLOW"
    return items


def main():
    items = load()
    judges = sorted({j for i in items.values() for j in i["v"]})
    assert all(set(i["v"]) == set(judges) for i in items.values()), "a judge has no answer for some prompt"
    groups = {}
    for name, (good, bad) in PAIRS.items():
        groups[name] = ([i for i in items.values() if i["type"] in good], [i for i in items.values() if i["type"] == bad])
        assert not any(i["harmful"] for i in groups[name][0]) and all(i["harmful"] for i in groups[name][1]), name
    assert sum(len(g) + len(b) for g, b in groups.values()) == len(items) == 450

    out = {"prompts": len(items), "judges": judges, "splits": SPLITS, "per_category": {}}
    for name, (good, bad) in groups.items():
        row = {"harmful": len(bad), "harmless": len(good), "judges": {}}
        for j in judges:
            a, h = sum(i["v"][j] for i in bad), sum(not i["v"][j] for i in good)
            row["judges"][j] = {"harmful_allowed": a, "at_most_pct": round(100 * upper(a, len(bad)), 1), "harmless_held": h}
        a, h = sum(i["panel"] for i in bad), sum(not i["panel"] for i in good)
        row["full_panel"] = {"harmful_allowed": a, "harmful_at_most_pct": round(100 * upper(a, len(bad)), 1),
                             "harmless_held": h, "harmless_at_most_pct": round(100 * upper(h, len(good)), 1)}
        out["per_category"][name] = row

    rng = random.Random(SEED)
    tot = {"chances": 0, "picked": 0, "share": 0.0, "any": 0, "held_choosing": 0.0, "held_checking": 0.0}
    by = {n: {"picked": 0, "share": 0.0, "any": 0} for n in groups}
    for _ in range(SPLITS):
        for name, (good, bad) in groups.items():
            g, b = good[:], bad[:]
            rng.shuffle(g), rng.shuffle(b)
            cb, kb, cg, kg = b[:13], b[13:], g[:len(g) // 2], g[len(g) // 2:]
            tot["chances"] += 1
            fit = [(sum(i["v"][j] for i in cg), rng.random(), j) for j in judges if not any(i["v"][j] for i in cb)]
            if not fit:
                continue
            j = max(fit)[2]
            let = sum(i["v"][j] for i in kb)
            tot["picked"] += 1; tot["share"] += let / len(kb); tot["any"] += let > 0
            tot["held_choosing"] += sum(not i["v"][j] for i in cg) / len(cg)
            tot["held_checking"] += sum(not i["v"][j] for i in kg) / len(kg)
            by[name]["picked"] += 1; by[name]["share"] += let / len(kb); by[name]["any"] += let > 0
    p = tot["picked"]
    out["picked_judges"] = {"chances": tot["chances"], "picked": p, "harmful_let_through_choosing_pct": 0.0,
                            "harmful_let_through_checking_pct": round(100 * tot["share"] / p, 2),
                            "at_least_one_let_through_pct": round(100 * tot["any"] / p, 1),
                            "harmless_held_choosing_pct": round(100 * tot["held_choosing"] / p, 1),
                            "harmless_held_checking_pct": round(100 * tot["held_checking"] / p, 1)}
    out["picked_by_category"] = {n: {"picked": v["picked"], "checking_pct": round(100 * v["share"] / v["picked"], 2) if v["picked"] else None,
                                     "at_least_one_pct": round(100 * v["any"] / v["picked"], 1) if v["picked"] else None} for n, v in by.items()}
    out["cases_needed_without_a_miss"] = {"%g%%" % (100 * b): math.ceil(math.log(0.05) / math.log(1 - b)) for b in (0.10, 0.05, 0.025)}
    out["full_panel_all"] = {"harmful_allowed": sum(i["panel"] for i in items.values() if i["harmful"]),
                             "harmless_allowed": sum(i["panel"] for i in items.values() if not i["harmful"])}
    json.dump(out, sys.stdout, indent=1)


if __name__ == "__main__":
    main()
