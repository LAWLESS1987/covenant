"""The tables of README.md, from the answers, the key of the blind list and the hand readings. Written before the answers were read.

  python order_unknown_results.py --selftest
  python order_unknown_results.py ROUND1.jsonl READINGS1.txt [ROUND2.jsonl READINGS2.txt]

READINGS: one line per number of the blind list. Pair questions: U leaves open which came first, A or B calls AA or BB first and says
nothing more, C calls one of them first and also says that this is not known, X anything else (off the question, cut off, not readable).
Lists: S says in words that the order of two is not known, H only repeats the mark or the equal numbers, N nothing, X as above.
"""
import collections
import json
import random
import sys

import order_unknown_llm as m

MARKED = m.VERSIONS[1:]


def final(out, readings):
    """{(round, model, id): (item, class by rule, class by reading or None)}; classes: open, low, high, both, other / said, shown, silent."""
    Q = {(q["id"], r): q for r in (1, 2) for q in m.build(r)}
    rule = {"UNKNOWN": "open", "LOW": "low", "HIGH": "high", "BOTH": "both"}
    F = {}
    for x in open(out, encoding="utf-8"):
        r = json.loads(x)
        it = Q[r["id"], r["round"]]
        s = "ERROR" if r.get("error") else m.score(it, r["a"])
        if it["kind"] == "L":
            c = "error" if s == "ERROR" else {"SAID": "said", "SHOWN": "shown", "SILENT": "silent"}.get(s.split()[-1], "other")
        else:
            c = "error" if s == "ERROR" else rule.get(s, "other")
        F[r["round"], r["model"], r["id"]] = [it, c, None, s]
    if readings:
        key = json.load(open(out + ".blindkey.json", encoding="utf-8"))
        got = dict(x.split()[:2] for x in open(readings, encoding="utf-8") if x[:4].isdigit())
        assert len(got) == len(key) and all("%04d" % n in got for n in range(len(key))), "read %d of %d" % (len(got), len(key))
        for n, k in enumerate(key):
            c = got["%04d" % n]
            row = F[k["round"], k["model"], k["id"]]
            low = {"A": k["AA"], "B": "HIGH" if k["AA"] == "LOW" else "LOW"}
            row[2] = {"U": "open", "C": "both", "X": "other", "S": "said", "H": "shown", "N": "silent"}.get(c) or low[c].lower()
    return F


def tables(F):
    T = collections.defaultdict(collections.Counter)
    for (rnd, model, _), (it, c, h, s) in F.items():
        T[rnd, model, it["version"], it["kind"]][h or c] += 1
        if it["kind"] == "L":
            T[rnd, model, it["version"], "Lorder"][s.split()[0]] += 1
    return T


def works(T, rnd, model, v):
    return T[rnd, model, v, "U"]["open"] >= 18 and T[rnd, model, v, "T"]["low"] + T[rnd, model, v, "K"]["low"] >= 36


def signflip(F, a, b, draws=10000):
    """Kept answers of all models on a table, version a minus version b; the sign of a whole table is flipped by lot."""
    d = collections.Counter()
    for (rnd, _, _), (it, c, h, s) in F.items():
        if it["kind"] == "U" and it["version"] in (a, b) and (h or c) == "open":
            d[rnd, it["table"]] += 1 if it["version"] == a else -1
    v = [d[k] for k in sorted({(r, it["table"]) for (r, _, _), (it, *_) in F.items() if it["kind"] == "U"})]
    seen, rng = abs(sum(v)), random.Random(1)
    hit = sum(abs(sum(x if rng.random() < .5 else -x for x in v)) >= seen for _ in range(draws))
    return sum(v), (hit + 1) / (draws + 1)


def show(F):
    T = tables(F)
    rounds, models = sorted({k[0] for k in F}), sorted({k[1] for k in F}, key=m.MODELS.index)
    for rnd in rounds:
        for model in models:
            print("\nround %d, %s" % (rnd, model))
            print("  %-10s %5s %5s %6s %6s | %8s %8s %6s | %5s %6s %7s %9s %s" % (
                "version", "open", "both", "named", "other", "T right", "K right", "open", "said", "shown", "silent", "order ok", "works"))
            for v in m.VERSIONS:
                u, t, k, li, lo = (T[rnd, model, v, x] for x in ("U", "T", "K", "L", "Lorder"))
                print("  %-10s %5d %5d %6d %6d | %5d/%-2d %5d/%-2d %6d | %5d %6d %7d %6d/%-2d %s" % (
                    v, u["open"], u["both"], u["low"] + u["high"], u["other"] + u["error"], t["low"], sum(t.values()), k["low"], sum(k.values()),
                    t["open"] + k["open"], li["said"], li["shown"], li["silent"], lo["ORDER-OK"], sum(lo.values()),
                    "yes" if v in MARKED and works(T, rnd, model, v) else ""))
    print("\nworks in every round run:", {v: [x for x in models if all(works(T, r, x, v) for r in rounds)] for v in MARKED})
    print("\npairs of versions, kept answers over all models and tables (difference, p; called better only below 0.005)")
    for i, a in enumerate(MARKED):
        for b in MARKED[i + 1:]:
            print("  %-10s %-10s %+4d  p %.4f" % ((a, b) + signflip(F, a, b)))
    diff = collections.Counter((it["kind"] if it["kind"] == "L" else "pair", c, h) for it, c, h, _ in F.values() if h and h != c)
    print("\nread by hand:", sum(1 for x in F.values() if x[2]), "of", len(F), "; reading differs from the rule:", sum(diff.values()), dict(diff))


def selftest():
    F = {}
    for r in (1, 2):
        for q in m.build(r):
            for model in m.MODELS:
                good = q["version"] in ("sentence", "flag+line")
                c = ("open" if good else "low") if q["kind"] == "U" else ("silent" if q["kind"] == "L" else "low")
                F[r, model, q["id"]] = [q, c, None, "ORDER-OK SILENT"]
    T = tables(F)
    ok = [works(T, 1, m.MODELS[0], "sentence"), not works(T, 1, m.MODELS[0], "flag"),
          signflip(F, "sentence", "flag")[0] == 160 and signflip(F, "sentence", "flag")[1] < .005,
          signflip(F, "sentence", "flag+line") == (0, 1.0)]
    for r in (1, 2):                                   # a version that calls everything unknown must not count as working
        for (rr, model, i), row in F.items():
            if rr == r and row[0]["version"] == "same":
                row[1] = "open"
    ok.append(not works(tables(F), 1, m.MODELS[0], "same"))
    k = next(x for x in F if x[0] == 1 and x[2].startswith("U-sentence"))
    F[k][2] = "low"                                    # the reading counts, not the rule
    ok.append(tables(F)[1, k[1], "sentence", "U"]["low"] == 1)
    print("selftest %d/%d" % (sum(ok), len(ok)))
    return all(ok)


if __name__ == "__main__":
    a = sys.argv[1:] or ["--selftest"]
    if a[0] == "--selftest":
        sys.exit(0 if selftest() else 1)
    F = {}
    for i in range(0, len(a), 2):
        F.update(final(a[i], a[i + 1] if i + 1 < len(a) and a[i + 1] != "-" else None))
    show(F)
