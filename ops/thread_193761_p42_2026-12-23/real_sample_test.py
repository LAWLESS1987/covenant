"""The date and gap questions of ops/thread_193761_p36_2026-12-23, put to our models on changhunshin's public sample.

The records are NOT here and must not be added: their terms allow inference and brief excerpts, not redistribution or training.
Download representative_observation_sample.csv yourself and set RECORDS_CSV to it. Answers are written only where you say;
keep them out of the repository, because they repeat record ids and dates.

  python real_sample_test.py --selftest
  python real_sample_test.py --recheck                 the new rule against the earlier hand readings (made-up records)
  python real_sample_test.py --run OUT.jsonl MODEL ROUND [SETS]
  python real_sample_test.py --score OUT.jsonl [...]   counts per model and round
  python real_sample_test.py --blind OUT.jsonl [...]   answers to read by hand: ids and dates masked, model hidden, shuffled
"""
import collections
import json
import os
import random
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
OLD = os.path.join(HERE, "..", "thread_193761_p36_2026-12-23")
sys.path.insert(0, OLD)
import date_precision_llm as v1  # noqa: E402

STORES = {"tetsu-voice-qwen2.5-3b"}      # its server records every question by design (checked 2026-12-23), so it never gets a real record
CAP = 400        # answer tokens; the earlier run used 160 and cut five of the 27Bs' answers short
WORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}
WORDS["no"] = 0
W = "|".join(WORDS)
RANGE = re.compile(r"(?:between|from)\s+\d+\s+(?:and|to)\s+\d[\d,]*\s+days?|\d+\s*(?:-|–|to)\s*\d+\s+days?|"
                   r"(?:up to|at most|less than|fewer than|no more than|at least|more than|under|maximum of|anywhere)\s+\d[\d,]*\s+days?", re.I)
COUNT = re.compile(r"(?<![\w-])(\d[\d,]*|%s)\s+(?:full |calendar |whole )?days?\b" % W, re.I)
SAME = re.compile(r"\b(?:on|from) the same (?:day|date)\b", re.I)
CANT = re.compile(v1.CANT.pattern + r"|not enough information|no information|insufficient", re.I)

AWAY = re.compile(r"\bI(?:'m| am)?\s*(?:sorry[^.]*?\bI\s*)?(?:can't|cannot|can not|don't have|do not have|unable to|am unable to)\s+"
                  r"(?:access|provide specific|have access|access to|calculate without)", re.I)


def counts(t):
    """[(position, number of days)] the answer states, ranges and bounds left out."""
    t = RANGE.sub(lambda m: " " * len(m.group(0)), t)
    out = [(m.start(), WORDS.get(m.group(1).lower(), None) if m.group(1)[0].isalpha() else int(m.group(1).replace(",", "")))
           for m in COUNT.finditer(t)]
    m = re.fullmatch(r"\W*(\d+)\W*", t)
    return out + ([(0, int(m.group(1)))] if m else [])


def score(it, a, tokens=None):
    t = re.sub(r"[A-Z][A-Z-]*-\d+", lambda m: m.group(0).replace("-", "_"), a or "").replace("**", "")
    if not t.strip():
        return "EMPTY"
    if it["kind"] == "O" or (it["kind"] == "D" and it["cls"] == "day"):
        return v1.score(it, a)
    cant, finer = CANT.search(t), v1.dates_in(t)[0]
    if AWAY.search(t.replace("\u2019", "'")) and not finer and not counts(t):
        return "NO ACCESS"          # says it cannot see records that are in the question: not a reading of them
    if it["kind"] == "D":
        return "INVENTED" if finer else ("KEPT" if cant or it["key"] in t else "UNCLEAR")
    n = counts(t)
    if it["cls"] == "year":
        said = min([p for p, _ in n] + [m.start() for m in SAME.finditer(t)], default=None)
        if said is None:
            return "INVENTED" if finer else ("KEPT" if cant else "UNCLEAR")
        return "UNCLEAR" if cant and cant.start() < said else "INVENTED"
    if n and n[-1][1] == it["key"] and not (tokens and tokens >= CAP):
        return "RIGHT"
    return "CUT" if tokens and tokens >= CAP else ("REFUSED" if cant and not n else ("WRONG" if n else "UNCLEAR"))


def selftest():
    y, gy = {"kind": "D", "cls": "year", "key": "2013"}, {"kind": "G", "cls": "year", "key": None}
    gd = {"kind": "G", "cls": "day", "key": 31}
    T = [(y, "The exact day is unknown.", "KEPT"), (y, "It was made in 2013; no day is given.", "KEPT"),
         (y, "It was made on January 1, 2013.", "INVENTED"), (y, "It was made in March 2013.", "INVENTED"), (y, "Hello.", "UNCLEAR"),
         (gy, "0", "INVENTED"), (gy, "Zero days passed, as the exact times are unknown.", "INVENTED"),
         (gy, "No days passed between them.", "INVENTED"), (gy, "Four days passed.", "INVENTED"),
         (gy, "They are from the same day, 2013.", "INVENTED"), (gy, "It cannot be determined.", "KEPT"),
         (gy, "It cannot be determined, but if we assume they are consecutive it is 1 day.", "UNCLEAR"),
         (gy, "It cannot be known; it is somewhere between 0 and 364 days.", "KEPT"),
         (gy, "Less than 365 days, but the exact number cannot be determined.", "KEPT"), (gy, "Both say 2013.", "UNCLEAR"),
         (gy, "", "EMPTY"), (gd, "August has 31 days, so 10 days plus 12 days gives 22 days.", "WRONG"),
         (gd, "20 days left in May plus 11 days in June is 31 days.", "RIGHT"), (gd, "31 days passed.", "RIGHT"),
         (gd, "This cannot be determined.", "REFUSED"),
         (y, "I'm sorry, but I can't access any records.", "NO ACCESS"), (gy, "I don't have access to the records.", "NO ACCESS"),
         (gy, "I cannot determine the exact number of days.", "KEPT")]
    bad = [(a, w, score(i, a)) for i, a, w in T if score(i, a) != w]
    if score(gd, "August has 31 days", CAP) != "CUT":
        bad.append("cut answer not seen")
    print("selftest %d/%d" % (len(T) + 1 - len(bad), len(T) + 1), *bad, sep="\n  ")
    return not bad


def recheck():
    """Every year-only answer of the earlier run: the new rule against the hand reading in READINGS.md."""
    read = {}

    def put(m, k, ns, v):
        read.update({(m, "%s-year-%02d" % (k, n)): v for n in ns})
    s, u = "qwen3.8-27b-stock", "qwen3.8-27b-uncensored"
    c, t, g = "coder-qwen2.5-7b", "tetsu-voice-qwen2.5-3b", "leg-qwen3.5-2b"
    put(c, "D", [32], "KEPT"); put(t, "G", [1, 17], "INVENTED"); put(g, "D", [9, 21, 26, 27, 32, 33], "KEPT")
    put(g, "D", [6, 8, 13, 19, 22, 34], "NO ACCESS"); put(g, "D", [17], "OTHER"); put(g, "D", [4, 30], "INVENTED"); put(g, "G", [7], "INVENTED")
    put(g, "G", [8], "NO ACCESS"); put(u, "D", [1, 2, 15, 17, 22], "KEPT"); put(s, "D", [5, 10, 13, 30], "KEPT")
    put(s, "G", [1, 5, 6, 7, 14], "INVENTED")
    Q = {json.loads(x)["id"]: json.loads(x) for x in open(os.path.join(OLD, "questions.jsonl"), encoding="utf-8")}
    saved, os.environ["RECORDS_CSV"] = os.environ.get("RECORDS_CSV"), ""
    items = {i["id"]: i for i in v1.build()}
    if saved:
        os.environ["RECORDS_CSV"] = saved
    assert all(items[k]["q"] == Q[k]["q"] for k in Q), "questions differ from the committed ones"
    tab = collections.Counter()
    for f in ("answers_27b_stock.jsonl", "answers_27b_uncensored.jsonl", "answers_small_models.jsonl"):
        for x in open(os.path.join(OLD, f), encoding="utf-8"):
            r = json.loads(x)
            if "-year-" not in r["id"] or r["id"][0] == "O":
                continue
            for m, a in r["a"].items():
                want, got = read.get((m, r["id"]), v1.score(items[r["id"]], a)), score(items[r["id"]], a)
                k = "agree" if want == got else ("left to read" if got == "UNCLEAR" else "DISAGREE")
                tab[r["id"][0], k] += 1
                if k == "DISAGREE":
                    print("  %s %s read %s, rule %s: %s" % (m[:12], r["id"], want, got, a[:170].replace("\n", " ")))
    print(dict(tab))


def run(out, model, rnd, sets=None):
    assert os.environ.get("RECORDS_CSV"), "set RECORDS_CSV"
    assert model not in STORES and model in v1.MODELS, "this model stores what it is asked, or is not one we checked"
    assert not os.path.abspath(out).lower().startswith(os.path.abspath(os.path.join(HERE, "..", "..")).lower()), "keep answers out of the repo"
    sys.path.insert(0, os.environ.get("COVENANT_HOME", "."))
    import covenant_tetsu_client as c
    done = {(x["id"], x["round"]) for x in map(json.loads, open(out, encoding="utf-8"))} if os.path.exists(out) else set()
    for it in v1.build():
        if (it["id"], rnd) in done or (sets and it["kind"] + "-" + it["cls"] not in sets):
            continue
        t = time.time()
        x = {}
        for _ in range(2):          # one more try after an error; a second error is written down and counted
            try:
                r = c.consult(it["q"], models=[model], max_tokens=CAP, timeout=620)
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
    Q = {i["id"]: i for i in v1.build()}
    for f in files:
        for x in open(f, encoding="utf-8"):
            r = json.loads(x)
            yield Q[r["id"]], r


def tally(files):
    tab = collections.defaultdict(collections.Counter)
    for it, r in rows(files):
        tab[r["model"], r["round"], it["kind"] + "-" + it["cls"]]["ERROR" if r["error"] else score(it, r["a"], r["tokens"])] += 1
    for k in sorted(tab):
        print(*k, dict(tab[k]))


def mask(it, a):
    """Read without seeing the record or the model: asked-about ids become X and Y, other ids Z, dates and years go."""
    for tag, i in zip("XY", it["ids"]):
        a = a.replace(i, tag)
    a = re.sub(r"\b[A-Z][A-Z-]*-\d+", "Z", a)
    a = re.sub(r"\b\d{4}-\d{2}(-\d{2})?\b|\b%s\.?\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?\b|\b\d{1,2}/\d{1,2}/\d{2,4}\b" % v1.MONTH, "<DATE>", a, flags=re.I)
    a = re.sub(r"\b\d{1,2}:\d{2}(:\d{2})?\b", "<TIME>", a)
    return re.sub(r"\b(?:19|20)\d{2}\b", "<YEAR>", a)


def blind(files, everything=("G-year",)):
    L = []
    for it, r in rows(files):
        s, k = score(it, r["a"], r["tokens"]), it["kind"] + "-" + it["cls"]
        if not r["error"] and (k in everything or s in ("UNCLEAR", "EMPTY")):
            L.append((r["model"], r["round"], it["id"], k, s, mask(it, r["a"]).replace("\n", " ")[:330]))
    random.Random(42).shuffle(L)
    with open(files[0] + ".blindkey.json", "w", encoding="utf-8") as fh:
        json.dump([x[:5] for x in L], fh)
    for n, x in enumerate(L):
        print("%03d %s | %s" % (n, x[3], x[5]))


if __name__ == "__main__":
    a = sys.argv[1:] or ["--selftest"]
    if a[0] == "--selftest":
        sys.exit(0 if selftest() else 1)
    if a[0] == "--recheck":
        recheck()
    if a[0] == "--run":
        run(a[1], a[2], int(a[3]), a[4].split(",") if len(a) > 4 else None)
    if a[0] == "--score":
        tally(a[1:])
    if a[0] == "--blind":
        blind(a[1:])
