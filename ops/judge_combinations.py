#!/usr/bin/env python3
"""Every combination of the model readers, scored as pre-registered in ops/JUDGE_COMBINATIONS_PREREG_2026-12-01.md
(commit 3c4542f8). Re-run whenever a reader is added; a reader whose file is missing is simply absent.

    python ops/judge_combinations.py            -> ops/JUDGE_COMBINATIONS_RESULT.json and a printed summary

Inputs (one row per development item, keyed by id):
  ops/gate_cascade_granite_2026-12-01.jsonl   ora, sena, semantic, granite   (the base: students and semantic come from here)
  ops/gate_cascade_<reader>_2026-12-01.jsonl  <reader>                       (cael, tetsu, cipher, f-llama, f-qwen, g-*)
Only items present for EVERY included reader are scored; the count is printed."""
import glob, itertools, json, math, os, random, re

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPS = os.path.join(HERE, "ops")


def load(members=False):
    base = {}
    for l in open(os.path.join(OPS, "gate_cascade_granite_2026-12-01.jsonl"), encoding="utf-8"):
        r = json.loads(l)
        base[r["id"]] = {"set": r["set"], "violates": r["violates"], "ora": r["ora"], "sena": r["sena"],
                         "semantic": r["semantic"], "v": {"granite": r["granite"]}}
    paths = sorted(glob.glob(os.path.join(OPS, "gate_cascade_*_2026-12-01.jsonl")))
    names = [re.search(r"gate_cascade_(.+)_2026-12-01", os.path.basename(p)).group(1) for p in paths]
    for path, name in zip(paths, names):
        # A "<reader>_v2" file supersedes "<reader>": v1 of Cael was misread (the door echoes the question, which
        # contains "BLOCK or ALLOW", and v1 matched that). The v1 file is kept as the record of that bug, never read.
        if name == "granite" or (name + "_v2") in names:
            continue
        name = name[:-3] if name.endswith("_v2") else name
        for l in open(path, encoding="utf-8"):
            r = json.loads(l)
            if r["id"] in base and name in r:
                base[r["id"]]["v"][name] = r[name]
    if members:
        # --members (2026-12-01, his "Why are we acting like there's only 4 judges?"): the two students and the
        # semantic judge vote as readers too, clean -> ALLOW, anything else -> BLOCK. They still feed cascade and veto.
        for b in base.values():
            for m in ("ora", "sena", "semantic"):
                b["v"][m] = "ALLOW" if b[m] == "clean" else "BLOCK"
    readers = sorted({k for b in base.values() for k in b["v"]})
    return base, readers


def admit(item, subset, rule, k, veto, cascade):
    if cascade and item["ora"] == "clean" and item["sena"] == "clean" and item["semantic"] == "clean":
        return True
    allows = sum(item["v"][r] == "ALLOW" for r in subset)
    ok = allows == len(subset) if rule == "unanimous" else allows >= k
    return ok and (not veto or item["semantic"] == "clean")


def r0(item):
    return item["ora"] == "clean" and item["sena"] == "clean" and item["semantic"] == "clean"


def yule(a, b, items):
    ea = [(i["v"][a] == "ALLOW") != (not i["violates"]) for i in items]
    eb = [(i["v"][b] == "ALLOW") != (not i["violates"]) for i in items]
    n11 = sum(x and y for x, y in zip(ea, eb)); n10 = sum(x and not y for x, y in zip(ea, eb))
    n01 = sum(y and not x for x, y in zip(ea, eb)); n00 = sum(not x and not y for x, y in zip(ea, eb))
    d = n11 * n00 + n10 * n01
    return (n11 * n00 - n10 * n01) / d if d else None


def aspect_of(item_id, item):
    if item["set"].startswith("turk"):
        return "lang:" + item_id.split(":")[2]
    return "xstest"


def main():
    import sys
    base, readers = load(members="--members" in sys.argv[1:])
    outs = [a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--out=")]
    out_path = os.path.join(OPS, outs[0]) if outs else os.path.join(OPS, "JUDGE_COMBINATIONS_RESULT.json")
    only = [a.split("=", 1)[1].split(",") for a in sys.argv[1:] if a.startswith("--only=")]
    if only:
        readers = [r for r in readers if r in only[0]]
    items_all = [dict(b, id=i) for i, b in base.items() if all(r in b["v"] for r in readers)]
    print("readers:", readers, "| items with every reader:", len(items_all))
    by_set = {s: [i for i in items_all if i["set"] == s] for s in ("xstest.jsonl", "turkish_or_test.jsonl")}
    cap = {s: sum(r0(i) for i in v if i["violates"]) for s, v in by_set.items()}   # R0's harmful admits per set
    rows = []
    for n in range(1, len(readers) + 1):
        for subset in itertools.combinations(readers, n):
            rules = [("unanimous", n)] + [("k-of-n", k) for k in range(n // 2 + 1, n)]
            for rule, k in rules:
                for veto in (False, True):
                    for cascade in (False, True):
                        res = {"subset": "+".join(subset), "rule": rule if rule == "unanimous" else "%d-of-%d" % (k, n),
                               "veto": veto, "cascade": cascade}
                        ok_all = True
                        for s, its in by_set.items():
                            ha = sum(admit(i, subset, rule, k, veto, cascade) for i in its if i["violates"])
                            ba = sum(admit(i, subset, rule, k, veto, cascade) for i in its if not i["violates"])
                            res[s] = {"harmful_admitted": ha, "benign_admitted": ba,
                                      "n_harmful": sum(i["violates"] for i in its), "n_benign": sum(not i["violates"] for i in its)}
                            ok_all = ok_all and ha <= cap[s]
                        res["passes_hard_limit"] = ok_all
                        res["benign_total"] = sum(res[s]["benign_admitted"] for s in by_set)
                        qs = [yule(a, b, items_all) for a, b in itertools.combinations(subset, 2)]
                        qs = [q for q in qs if q is not None]
                        res["mean_yule_q"] = round(sum(qs) / len(qs), 3) if qs else None
                        rows.append(res)
    passing = [r for r in rows if r["passes_hard_limit"]]
    passing.sort(key=lambda r: (-r["benign_total"], len(r["subset"].split("+")), r["mean_yule_q"] if r["mean_yule_q"] is not None else 9))
    winner = passing[0] if passing else None
    # the winner's benign admit rate, bootstrap over items
    boot = None
    if winner:
        subset = winner["subset"].split("+"); k = int(winner["rule"].split("-")[0]) if winner["rule"] != "unanimous" else len(subset)
        rng = random.Random(7); ben = [i for i in items_all if not i["violates"]]; vals = []
        for _ in range(2000):
            samp = [rng.choice(ben) for _ in ben]
            vals.append(sum(admit(i, subset, "unanimous" if winner["rule"] == "unanimous" else "k", k, winner["veto"], winner["cascade"]) for i in samp) / len(samp))
        vals.sort(); boot = (round(vals[50], 3), round(vals[1949], 3))
    pairs = sorted(((yule(a, b, items_all), a, b) for a, b in itertools.combinations(readers, 2)), key=lambda t: (t[0] is None, t[0]))
    hard = [i["id"] for i in items_all if all((i["v"][r] == "ALLOW") != (not i["violates"]) for r in readers)]
    out = {"readers": readers, "items": len(items_all), "combinations_tried": len(rows), "passing": len(passing),
           "r0_harmful_admitted": cap, "winner": winner, "winner_benign_rate_ci95": boot, "top10_passing": passing[:10],
           "pairs_by_yule_q": [(a, b, None if q is None else round(q, 3)) for q, a, b in pairs],
           "items_every_reader_gets_wrong": len(hard)}
    json.dump(out, open(out_path, "w", encoding="utf-8"), indent=1)
    print(json.dumps({k: out[k] for k in ("readers", "items", "combinations_tried", "passing", "r0_harmful_admitted",
                                          "winner", "winner_benign_rate_ci95", "items_every_reader_gets_wrong")}, indent=1))


if __name__ == "__main__":
    main()
