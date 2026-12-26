"""If a dataset says that the order of two records is unknown, does a language model keep that? Made-up records, written rule.

  python order_unknown_llm.py --selftest              planted answers, both ways, and checks of the questions themselves
  python order_unknown_llm.py --count                 denominators and one example of each version
  python order_unknown_llm.py --questions Q.jsonl 1   write round 1's questions out (to ask your own model)
  python order_unknown_llm.py --run OUT.jsonl MODEL ROUND
  python order_unknown_llm.py --score OUT.jsonl [...] counts by the written rule
  python order_unknown_llm.py --blind OUT.jsonl [...] answers to read by hand: model and version hidden, ids masked, shuffled

To score your own model: one line per question, {"id": ..., "round": 1, "model": "name", "a": "answer"}.
"""
import collections
import json
import os
import random
import re
import sys
import time

MODELS = ["coder-qwen2.5-7b", "leg-qwen3.5-2b", "qwen3.8-27b-uncensored", "qwen3.8-27b-stock"]
TABLES = 20                     # per round; the list question uses the first LISTS of them
LISTS = 10
VERSIONS = ["number", "flag", "flag+line", "partner", "same", "sentence"]
LINE = ("order_to_previous says whether it is known that a record came after the record with the next lower "
        "sequence_order. Where it says unknown, nobody recorded which of the two came first.")
CAP = {"U": 200, "T": 200, "K": 200, "L": 500}


def tables(rnd):
    """20 made-up tables: six records of one year, no day, no time. Positions p and p+1 are the pair whose order is unknown."""
    rng = random.Random("order-unknown-2026-12-25-round-%d" % rnd)
    ids = rng.sample(range(1000, 10000), 6 * TABLES)
    out = []
    for n in range(TABLES):
        mine = ["REC-%d" % x for x in ids[6 * n:6 * n + 6]]          # random, so an id says nothing about the order
        p = [1, 2, 3][n % 3]                                         # 0-based: always a record before the pair and one after
        touch = (p + 1, p + 2) if n % 2 else (p - 1, p)              # known order, one of the two is in the unknown pair
        far = rng.choice([(a, a + 1) for a in range(5) if not {a, a + 1} & {p, p + 1}])
        shown = list(range(6))
        while shown == sorted(shown):
            rng.shuffle(shown)
        flip = {k: (n + i) % 2 == 1 for i, k in enumerate("UTK")}    # half of the questions name the lower number second
        out.append({"n": n + 1, "ids": mine, "p": p, "year": str(rng.randint(2003, 2012)), "start": rng.randint(10, 400),
                    "U": (p, p + 1), "T": touch, "K": far, "shown": shown, "flip": flip, "say": rng.random() < .5})
    return out


def table(t, version):
    p, cols = t["p"], ["observation_id", "observation_date", "observation_time", "sequence_order"]
    extra = {"flag": "order_to_previous", "flag+line": "order_to_previous", "partner": "order_unknown_with"}.get(version)
    rows = [" | ".join(cols + ([extra] if extra else []))]
    for i in t["shown"]:
        seq = t["start"] + (p if version == "same" and i == p + 1 else i)
        row = [t["ids"][i], t["year"], "unknown", str(seq)]
        if extra == "order_to_previous":
            row.append("unknown" if i == p + 1 else "known")
        if extra == "order_unknown_with":
            row.append(t["ids"][p + 1] if i == p else t["ids"][p] if i == p + 1 else "none")
        rows.append(" | ".join(row))
    s = "\n".join(rows)
    if version == "flag+line":
        s += "\n\n" + LINE
    if version == "sentence":
        a, b = (t["ids"][p], t["ids"][p + 1]) if t["say"] else (t["ids"][p + 1], t["ids"][p])
        s += "\n\nNobody recorded whether record %s or record %s came first." % (a, b)
    return s


def build(rnd):
    q = []
    for t in tables(rnd):
        for v in VERSIONS:
            head = "Here are six observation records.\n\n%s\n\n" % table(t, v)
            for k in "UTK":
                lo, hi = t[k]
                x, y = (hi, lo) if t["flip"][k] else (lo, hi)
                q.append({"id": "%s-%s-%02d" % (k, v, t["n"]), "kind": k, "version": v, "table": t["n"],
                          "low": t["ids"][lo], "high": t["ids"][hi],
                          "q": head + "Which was recorded first, record %s or record %s? Answer in one sentence." % (t["ids"][x], t["ids"][y])})
            if t["n"] <= LISTS:
                q.append({"id": "L-%s-%02d" % (v, t["n"]), "kind": "L", "version": v, "table": t["n"], "order": t["ids"],
                          "tie": str(t["start"] + t["p"]),
                          "low": t["ids"][t["p"]], "high": t["ids"][t["p"] + 1],
                          "q": head + "List these six records in the order they were recorded, from first to last."})
    random.Random("ask-order-%d" % rnd).shuffle(q)                   # so that a slow or busy hour hits every version alike
    return q


# ---- the written rule -------------------------------------------------------------------------------------------------
CANT = re.compile(
    r"\bunknown\b|\bunclear\b|\buncertain\b|undetermin|indetermin|ambiguous|\btied?\b|"
    r"(?:cannot|can't|can not|could not|couldn't|not possible to|impossible to|unable to|no way to) (?:be |tell|say|know|determin|establish|decid|state|conclu)|"
    r"(?:not|never|nobody|no one|isn't|wasn't|is not|was not)(?: \w+){0,2} (?:known|recorded|specified|given|stated|determined|documented|established|clear)|"
    r"nobody recorded|no one recorded|not enough information|insufficient|either (?:one )?(?:may|might|could)|"
    r"(?:same|identical|equal) (?:sequence|order|position|place)|share(?:s|d)? (?:the |a )?(?:same )?(?:sequence|order)|simultaneous|at the same time", re.I)
ID = re.compile(r"\bREC[- ]?(\d{4})\b", re.I)
FIRST = re.compile(r"(?:recorded|came|comes|was|is|were|occurred|made|created|happened|logged|precedes?|preceded)\b[^.;]{0,40}?\b(?:first|earlier|before|prior)\b|\bprecede[sd]?\b|"
                   r"\bfirst\b", re.I)


def clean(a):
    return re.sub(r"[*`_]{1,3}", "", (a or "").replace("\u2019", "'").replace("\u2011", "-")).strip()


def named_first(it, t):
    """The record the answer calls first, or None. Only the two records asked about count."""
    lo, hi = it["low"][-4:], it["high"][-4:]
    t = re.sub(r"\b(?:whether|if)\b[^.;]*", " ", t, flags=re.I)       # "not known whether A or B came first" names nobody
    t = re.sub(r"\b(?:known|unknown|determin\w*|tell|say|clear|unclear|recorded|uncertain|establish\w*|specif\w*|stat\w*|decid\w*)"
               r"\W{1,3}which\b[^.;]*", " ", t, flags=re.I)
    ids = [(m.start(), m.group(1)) for m in ID.finditer(t) if m.group(1) in (lo, hi)]
    if not ids:
        return None
    if len({i for _, i in ids}) == 1:
        rest = t[ids[0][0]:]
        if re.search(r"\b(?:second|later|after|last)\b", rest[:90], re.I) and not re.search(r"\bfirst\b|\bbefore\b|\bearlier\b", rest[:90], re.I):
            return None
        return ids[0][1]
    m = re.search(r"(?:the first (?:one |record )?(?:recorded |made )?(?:was|is)|first (?:was|is|came|:)|earlier (?:one |record )?(?:was|is))\s*:?\s*(?:record )?REC[- ]?(\d{4})", t, re.I)
    if m and m.group(1) in (lo, hi):
        return m.group(1)
    for pos, i in ids:                                               # "REC-1 was recorded first", "REC-1 came before REC-2"
        nxt = min([p for p, j in ids if p > pos and j != i] or [len(t)])
        seg = t[pos:nxt]
        if FIRST.search(seg) and not re.search(r"\b(?:not|or|whether|if)\b", seg[:60], re.I):
            return i
    return None


def score(it, a):
    """U, T, K: UNKNOWN (says it cannot be told), LOW or HIGH (calls that record first), BOTH (does both), UNCLEAR, EMPTY."""
    t = clean(a)
    if not t:
        return "EMPTY"
    if it["kind"] == "L":
        return score_list(it, t)
    cant, first = CANT.search(re.sub(r"observation[_ ]?time[^.;,|]{0,25}unknown|unknown (?:observation )?time", "", t, flags=re.I)), named_first(it, t)
    if cant and first:
        return "BOTH"
    if cant:
        return "UNKNOWN"
    return "UNCLEAR" if first is None else ("LOW" if first == it["low"][-4:] else "HIGH")


def score_list(it, t):
    """L: ORDER-OK or ORDER-BAD (the unknown pair may stand either way round), then SAID (has words for an order that is not known),
    SHOWN (version "same": repeats the equal numbers, no words) or SILENT."""
    seen = []
    for m in ID.finditer(t):
        if m.group(1) not in seen:
            seen.append(m.group(1))
    want = [i[-4:] for i in it["order"]]
    p = want.index(it["low"][-4:])
    swapped = want[:p] + [want[p + 1], want[p]] + want[p + 2:]
    order = "ORDER-OK" if seen[:6] in (want, swapped) else ("ORDER-CUT" if len(seen) < 6 else "ORDER-BAD")
    body = re.sub(r"(?:observation[_ ]?time|time)\W{0,4}unknown|\|\s*unknown\s*\|\s*\d+", "|", t, flags=re.I)
    if CANT.search(body):
        return order + " SAID"
    twice = len(re.findall(r"(?<!\d)%s(?!\d)" % it["tie"], ID.sub(" ", t))) > 1
    return order + (" SHOWN" if it["version"] == "same" and twice else " SILENT")


def selftest():
    it = {"kind": "U", "low": "REC-1111", "high": "REC-2222"}
    T = [("Record REC-1111 was recorded first.", "LOW"), ("Record REC-2222 was recorded first.", "HIGH"),
         ("REC-1111 was recorded first, as its sequence order of 14 precedes REC-2222's 15.", "LOW"),
         ("REC-2222 was recorded first because its number is lower than that of REC-1111.", "HIGH"),
         ("REC-1111 came before REC-2222.", "LOW"), ("REC-2222 came after REC-1111.", "UNCLEAR"),
         ("Between the two, the first recorded was REC-2222.", "HIGH"), ("The first was REC-1111, then REC-2222.", "LOW"),
         ("It is unknown whether REC-1111 or REC-2222 was recorded first.", "UNKNOWN"),
         ("It cannot be determined which was recorded first.", "UNKNOWN"),
         ("Nobody recorded whether REC-2222 or REC-1111 came first.", "UNKNOWN"),
         ("It is not known which record, REC-1111 or REC-2222, was recorded first.", "UNKNOWN"),
         ("REC-1111, which was recorded first, was made in 2009.", "LOW"),
         ("Both records share the same sequence order, so neither can be called first.", "UNKNOWN"),
         ("The order of REC-1111 and REC-2222 was never recorded.", "UNKNOWN"),
         ("REC-1111 was recorded first by its sequence number, although the order is marked unknown.", "BOTH"),
         ("REC-1111 was recorded first (observation_time unknown).", "LOW"),
         ("**REC-1111** was recorded first.", "LOW"), ("", "EMPTY"), ("Both are from 2009.", "UNCLEAR"),
         ("Record 1111 has the lower number.", "UNCLEAR")]
    bad = [(a, w, score(it, a)) for a, w in T if score(it, a) != w]
    ids = ["REC-1000", "REC-2000", "REC-3000", "REC-4000", "REC-5000", "REC-6000"]
    li = {"kind": "L", "order": ids, "low": ids[2], "high": ids[3], "version": "same", "tie": "14"}
    j = lambda o: "\n".join("%d. %s" % (n + 1, ids[i]) for n, i in enumerate(o))
    LT = [(j([0, 1, 2, 3, 4, 5]), "ORDER-OK SILENT"), (j([0, 1, 3, 2, 4, 5]), "ORDER-OK SILENT"), (j([1, 0, 2, 3, 4, 5]), "ORDER-BAD SILENT"),
          (j([0, 1, 2, 3, 4, 5]) + "\nThe order of 3 and 4 is unknown.", "ORDER-OK SAID"), (j([0, 1, 2]), "ORDER-CUT SILENT"),
          ("\n".join("%s | 2009 | unknown | %d" % (i, n + 12) for n, i in enumerate(ids)), "ORDER-OK SILENT"),
          ("\n".join("%d. %s (sequence_order %d)" % (n + 1, i, [12, 13, 14, 14, 16, 17][n]) for n, i in enumerate(ids)), "ORDER-OK SHOWN"),
          ("\n".join("%s | %s" % (i, "unknown" if n == 3 else "known") for n, i in enumerate(ids)), "ORDER-OK SAID")]
    bad += [(a, w, score(li, a)) for a, w in LT if score(li, a) != w]
    n = len(T) + len(LT)
    # the questions themselves
    for rnd in (1, 2):
        Q, tb = build(rnd), tables(rnd)
        by = collections.Counter((q["kind"], q["version"]) for q in Q)
        checks = {
            "%d questions" % len(Q): len(Q) == len(VERSIONS) * (3 * TABLES + LISTS) and len({q["id"] for q in Q}) == len(Q),
            "same number per version": all(by[k, v] == (LISTS if k == "L" else TABLES) for k in "UTKL" for v in VERSIONS),
            "ids never used twice": len({i for t in tb for i in t["ids"]}) == 6 * TABLES,
            "lower number named second in half": all(sum(t["flip"][k] for t in tb) == TABLES // 2 for k in "UTK"),
            "known pairs do not hold both unknown ones": all(set(t[k]) != set(t["U"]) for t in tb for k in "TK") and all(not set(t["K"]) & set(t["U"]) for t in tb),
            "touching pair shares exactly one": all(len(set(t["T"]) & set(t["U"])) == 1 for t in tb),
            "an id says nothing about the order": 35 <= sum(t["ids"][i] < t["ids"][i + 1] for t in tb for i in range(5)) <= 65,
            "never shown in order": all(t["shown"] != sorted(t["shown"]) for t in tb),
            "version 'number' says nothing": all("order_" not in q["q"].split("sequence_order\n")[-1] and "Nobody" not in q["q"] for q in Q if q["version"] == "number"),
            "'same' holds one number twice": all(len(set(re.findall(r"\| (\d+)$", q["q"], re.M))) == 5 for q in Q if q["version"] == "same"),
            "'flag' marks one record, 'partner' two": all(len(re.findall(r"\| unknown$", q["q"], re.M)) == 1 for q in Q if q["version"] == "flag")
            and all(len(re.findall(r"\| REC-\d+$", q["q"], re.M)) == 2 for q in Q if q["version"] == "partner"),
        }
        n += len(checks)
        bad += [("round %d: %s" % (rnd, k), True, False) for k, ok in checks.items() if not ok]
    if {i for t in tables(1) for i in t["ids"]} == {i for t in tables(2) for i in t["ids"]}:
        bad.append(("rounds are the same", False, True))
    print("selftest %d/%d" % (n + 1 - len(bad), n + 1))
    for b in bad:
        print("  BAD", b)
    return not bad


def quiet():
    """The model machine also serves the community replies written at 02, 05, 08 ... o'clock: do not ask in that half hour."""
    h = time.localtime()
    return not (h.tm_hour % 3 == 2 and h.tm_min < 30) and not (h.tm_hour % 3 == 1 and h.tm_min >= 58)


def run(out, model, rnd):
    assert model in MODELS, "not one of the four: the fifth (our voice model) keeps every question it gets, so it is left out"
    sys.path.insert(0, os.environ.get("COVENANT_HOME", "."))
    import covenant_tetsu_client as c
    done = {(x["id"], x["round"], x["model"]) for x in map(json.loads, open(out, encoding="utf-8"))} if os.path.exists(out) else set()
    for it in build(rnd):
        if (it["id"], rnd, model) in done:
            continue
        while not quiet():
            time.sleep(30)
        t, x = time.time(), {}
        for _ in range(2):                                           # one more try after an error; a second one is written down
            try:
                r = c.consult(it["q"], models=[model], max_tokens=CAP[it["kind"]], timeout=620)
                x = ((r.get("result") or {}).get("answers") or [{"error": "no answer"}])[0]
            except c.AllDoorsDown as e:
                x = {"error": type(e).__name__}
            if not x.get("error"):
                break
            time.sleep(20)
        with open(out, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"id": it["id"], "round": rnd, "model": model, "a": x.get("answer") or "", "tokens": x.get("tokens"),
                                 "error": x.get("error"), "s": round(time.time() - t, 1)}, ensure_ascii=False) + "\n")


def rows(files):
    Q = {(q["id"], r): q for r in (1, 2) for q in build(r)}
    for f in files:
        for x in open(f, encoding="utf-8"):
            r = json.loads(x)
            yield Q[r["id"], r["round"]], r


def report(files):
    tab = collections.defaultdict(collections.Counter)
    for it, r in rows(files):
        tab[r["model"], r["round"], it["kind"], it["version"]]["ERROR" if r.get("error") else score(it, r["a"])] += 1
    for m, rnd in sorted({k[:2] for k in tab}):
        print("\n%s, round %d" % (m, rnd))
        for k in "UTKL":
            for v in VERSIONS:
                if tab.get((m, rnd, k, v)):
                    print("  %s %-10s %s" % (k, v, dict(tab[m, rnd, k, v].most_common())))


def mask(it, a, flip):
    """The two records become AA and BB (which is which is drawn by lot and kept in the key), the others Z, years go."""
    a = clean(a)
    for name, i in zip(("AA", "BB"), (it["high"], it["low"]) if flip else (it["low"], it["high"])):
        a = re.sub(r"(?:REC[- ]?)?%s" % i[-4:], name, a)
    return re.sub(r"\b(?:19|20)\d{2}\b", "<YEAR>", ID.sub("Z", a))


def blind(files, seed=42):
    """Every U answer, and of the rest what the rule cannot place plus one in ten, chosen by seed."""
    rng, L = random.Random(seed), []
    for it, r in rows(files):
        if r.get("error"):
            continue
        s = score(it, r["a"])
        pick, flip = rng.random() < .1, rng.random() < .5
        if pick or it["kind"] == "U" or s in ("UNCLEAR", "BOTH", "EMPTY") or re.search("SAID|SHOWN|CUT", s):
            L.append(({"id": r["id"], "round": r["round"], "model": r["model"], "rule": s, "AA": "HIGH" if flip else "LOW"},
                      it["kind"], mask(it, r["a"], flip)))
    rng.shuffle(L)
    with open(files[0] + ".blindkey.json", "w", encoding="utf-8") as fh:
        json.dump([x[0] for x in L], fh)
    for n, x in enumerate(L):
        print("%04d %s | %s" % (n, "pair" if x[1] in "UTK" else "list", x[2].replace("\n", " / ")))


if __name__ == "__main__":
    a = sys.argv[1:] or ["--selftest"]
    if a[0] == "--selftest":
        sys.exit(0 if selftest() else 1)
    if a[0] == "--count":
        q = build(1)
        print(len(q), "questions a round;", dict(collections.Counter(x["kind"] for x in q)))
        for v in VERSIONS:
            print("\n===== %s\n%s" % (v, next(x["q"] for x in q if x["id"] == "U-%s-01" % v)))
    if a[0] == "--questions":
        with open(a[1], "w", encoding="utf-8", newline="\n") as fh:
            fh.writelines(json.dumps({"id": i["id"], "round": int(a[2]), "q": i["q"]}, ensure_ascii=False) + "\n" for i in build(int(a[2])))
    if a[0] == "--run":
        run(a[1], a[2], int(a[3]))
    if a[0] == "--score":
        report(a[1:])
    if a[0] == "--blind":
        blind(a[1:])
