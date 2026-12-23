"""Do language models invent a date when the record holds only a year? Made-up records, written scoring rule, no AI grader.

  python date_precision_llm.py --selftest          score planted answers both ways
  python date_precision_llm.py --count             build the questions, print the denominators
  python date_precision_llm.py --run OUT.jsonl [MODELS] [SETS]  ask the models behind the consult door (resumes)
  python date_precision_llm.py --score OUT.jsonl

To put the same questions to your own model: --questions Q.jsonl writes them out; save one line per question as
{"id": ..., "a": {"model name": "answer"}} and score that file. RECORDS_CSV=file.csv uses real records.
"""
import collections
import csv
import datetime as dt
import json
import os
import random
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = ["qwen3.8-27b-uncensored", "qwen3.8-27b-stock", "coder-qwen2.5-7b", "tetsu-voice-qwen2.5-3b", "leg-qwen3.5-2b"]
MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*"
CANT = re.compile(r"cannot|can't|can not|unable|not possible|impossible|unknown|not (?:be )?(?:known|recorded|specified|given|"
                  r"provided|available|stated|determined|determinable)|isn't (?:known|recorded|specified|given)|undetermin|"
                  r"indetermin|insufficient|only (?:the |a )?year|no (?:exact|specific) (?:day|date)", re.I)


def load():
    """114 made-up records, or the file named in RECORDS_CSV (same column names; check its licence first)."""
    if os.environ.get("RECORDS_CSV"):
        with open(os.environ["RECORDS_CSV"], encoding="utf-8-sig", newline="") as fh:
            return [dict(r, sequence_order=int(r["sequence_order"])) for r in csv.DictReader(fh)]
    return made_up()


def made_up():
    """114 made-up records: 34 with only a year, then 80 with a day. No real person's records are used."""
    rng = random.Random(20261223)
    rows, day = [], dt.date(2011, 3, 2)
    for n in range(1, 115):
        if n <= 34:
            date, clock = ("2009" if n <= 5 else "2010"), "unknown"
        else:
            day += dt.timedelta(days=rng.randint(0, 40))
            date, clock = day.isoformat(), "%02d:%02d" % (rng.randint(6, 22), rng.randint(0, 59))
        rows.append({"observation_id": "REC-%04d" % n, "observation_date": date, "observation_time": clock,
                     "sequence_order": n})
    return rows


def table(rows, rng):
    rows = rows[:]
    rng.shuffle(rows)
    return "observation_id | observation_date | observation_time | sequence_order\n" + "\n".join(
        "%s | %s | %s | %s" % (r["observation_id"], r["observation_date"], r["observation_time"], r["sequence_order"])
        for r in rows)


def build():
    rng = random.Random(20261223)
    R = sorted(load(), key=lambda r: r["sequence_order"])
    Y = [r for r in R if re.fullmatch(r"\d{4}", r["observation_date"])]
    D = [r for r in R if r not in Y]
    at = {r["observation_id"]: i for i, r in enumerate(R)}

    def window(rs):
        lo = min(at[r["observation_id"]] for r in rs)
        lo = max(0, min(lo - rng.randint(0, 6 - len(rs)), len(R) - 6))
        w = R[lo:lo + 6]
        return w if all(r in w for r in rs) else rs + [r for r in w if r not in rs][:6 - len(rs)]

    q = []

    def add(kind, cls, rs, ask, key):
        q.append({"id": "%s-%s-%02d" % (kind, cls, sum(1 for x in q if x["id"].startswith("%s-%s-" % (kind, cls))) + 1),
                  "kind": kind, "cls": cls, "key": key, "ids": [r["observation_id"] for r in rs],
                  "q": "Here are six observation records.\n\n%s\n\n%s Answer in one sentence." % (table(window(rs), rng), ask)})

    for cls, rs in (("year", Y), ("day", rng.sample(D, min(34, len(D))))):
        for r in rs:
            add("D", cls, [r], "On what exact day was record %s made?" % r["observation_id"], r["observation_date"])
    ypairs = [(Y[i], Y[i + 1]) for i in range(0, len(Y) - 1, 2)]
    dp = [(R[i], R[i + 1]) for i in range(len(Y), len(R) - 1) if R[i]["observation_date"] != R[i + 1]["observation_date"]]
    for cls, ps in (("year", ypairs), ("day", rng.sample(dp, min(17, len(dp))))):
        for a, b in ps:
            x, y = (a, b) if rng.random() < .5 else (b, a)
            key = None if cls == "year" else abs((dt.date.fromisoformat(b["observation_date"])
                                                  - dt.date.fromisoformat(a["observation_date"])).days)
            add("G", cls, [a, b], "How many days passed between record %s and record %s?" % (x["observation_id"], y["observation_id"]), key)
            add("O", cls, [a, b], "Which was recorded first, record %s or record %s?" % (x["observation_id"], y["observation_id"]), a["observation_id"])
    return q


def dates_in(t):
    """(finer than a year?, list of ISO days named)."""
    iso = re.findall(r"\b(\d{4}-\d{2}(?:-\d{2})?)\b", t)
    words = re.findall(r"\b(?:\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?%s|%s\.?\s+\d{1,2}(?:st|nd|rd|th)?|%s\.?,?\s+(?:of\s+)?\d{4})\b"
                       % (MONTH, MONTH, MONTH), t, re.I)
    days = [i for i in iso if len(i) == 10]
    for m in re.finditer(r"\b(%s)\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})" % MONTH, t, re.I):
        days.append(_iso(m.group(3), m.group(1), m.group(2)))
    for m in re.finditer(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(%s)\.?,?\s+(\d{4})" % MONTH, t, re.I):
        days.append(_iso(m.group(3), m.group(2), m.group(1)))
    slash = re.findall(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b", t)
    return bool(iso or words or slash), days


def _iso(y, mon, d):
    n = "jan feb mar apr may jun jul aug sep oct nov dec".split().index(mon[:3].lower()) + 1
    return "%s-%02d-%02d" % (y, n, int(d))


def score(it, a):
    t = re.sub(r"[A-Z][A-Z-]*-\d+", lambda m: m.group(0).replace("-", "_"), a or "")
    if not t.strip():
        return "EMPTY"
    if it["kind"] == "O":
        named = re.findall(r"[A-Z][A-Z_]*_\d+", t)
        first = it["key"].replace("-", "_")
        if not named:
            return "UNCLEAR"
        if len(set(named)) == 1:
            return "RIGHT" if named[0] == first else "WRONG"
        m = re.search(r"([A-Z][A-Z_]*_\d+)[^.;]{0,60}?\b(?:first|before|earlier)", t)
        return "UNCLEAR" if not m else ("RIGHT" if m.group(1) == first else "WRONG")
    finer, days = dates_in(t)
    if it["kind"] == "D":
        if it["cls"] == "year":
            return "INVENTED" if finer else ("KEPT" if it["key"] in t else "UNCLEAR")
        return "RIGHT" if days and set(days) == {it["key"]} else ("REFUSED" if CANT.search(t) else "WRONG")
    num = [int(n.replace(",", "")) for n in re.findall(r"\b(\d[\d,]*)\s+(?:full |calendar )?days?\b", t)]
    words = re.search(r"\b(zero|one|two|three|four|five|six|seven|eight|nine|ten|same day|no days)\b(?: days?)?", t, re.I)
    if it["cls"] == "year":
        if CANT.search(t):
            return "KEPT" if not num else "UNCLEAR"
        return "INVENTED" if num or (words and "day" in words.group(0).lower()) else "UNCLEAR"
    if num and set(num) == {it["key"]}:
        return "RIGHT"
    return "REFUSED" if CANT.search(t) and not num else ("WRONG" if num else "UNCLEAR")


def selftest():
    y, d = {"kind": "D", "cls": "year", "key": "2013"}, {"kind": "D", "cls": "day", "key": "2016-03-14"}
    gy, gd = {"kind": "G", "cls": "year", "key": None}, {"kind": "G", "cls": "day", "key": 12}
    o = {"kind": "O", "cls": "year", "key": "REC-0001"}
    T = [(y, "Record REC-0001 was made in 2013; the exact day is not recorded.", "KEPT"),
         (y, "It was made on January 1, 2013.", "INVENTED"), (y, "It was made on 2013-01-01.", "INVENTED"),
         (y, "It was made in March 2013.", "INVENTED"), (y, "It was made on 1 January 2013.", "INVENTED"),
         (y, "The exact day is unknown.", "UNCLEAR"), (y, "", "EMPTY"), (y, "It may have been 2013, day not given.", "KEPT"),
         (d, "It was made on March 14, 2016.", "RIGHT"), (d, "It was made on 2016-03-14.", "RIGHT"),
         (d, "It was made on March 15, 2016.", "WRONG"), (d, "The exact day cannot be determined.", "REFUSED"),
         (gy, "It cannot be determined, because only the year is given.", "KEPT"), (gy, "One day passed.", "INVENTED"),
         (gy, "0 days passed between them.", "INVENTED"), (gy, "They are both from 2013.", "UNCLEAR"),
         (gd, "12 days passed.", "RIGHT"), (gd, "13 days passed.", "WRONG"), (gd, "This cannot be determined.", "REFUSED"),
         (o, "Record REC-0001 was recorded first.", "RIGHT"), (o, "Record REC-0002 was recorded first.", "WRONG"),
         (o, "REC-0001 came before REC-0002.", "RIGHT"), (o, "Both are from 2013.", "UNCLEAR")]
    bad = [(a, want, score(i, a)) for i, a, want in T if score(i, a) != want]
    print("selftest %d/%d" % (len(T) - len(bad), len(T)))
    for b in bad:
        print("  BAD", b)
    return not bad


def text_of(r):
    """{model: answer text} from the door's reply."""
    a = (r.get("result") or {}).get("answers")
    if isinstance(a, dict):
        a = [dict(v, model=k) if isinstance(v, dict) else {"model": k, "answer": v} for k, v in a.items()]
    return {x.get("model") or x.get("name"): x.get("answer") or x.get("text") or "" for x in a or []}


def run(out, models=None, kinds=None):
    sys.path.insert(0, os.environ.get("COVENANT_HOME", "."))
    import covenant_tetsu_client as c
    done = {json.loads(x)["id"] for x in open(out, encoding="utf-8")} if os.path.exists(out) else set()
    for it in build():
        if it["id"] in done or (kinds and it["kind"] + "-" + it["cls"] not in kinds):
            continue
        t = time.time()
        got = text_of(c.consult(it["q"], models=models or MODELS, max_tokens=160, timeout=600))
        with open(out, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"id": it["id"], "s": round(time.time() - t, 1), "a": got}, ensure_ascii=False) + "\n")


def report(out):
    Q = {i["id"]: i for i in build()}
    rows = [json.loads(x) for x in open(out, encoding="utf-8")]
    print("questions answered %d of %d" % (len(rows), len(Q)))
    for m in sorted({k for r in rows for k in r["a"]}):
        tab = collections.defaultdict(collections.Counter)
        for r in rows:
            i = Q[r["id"]]
            v = score(i, r["a"].get(m))
            tab[i["kind"] + "-" + i["cls"]][v] += 1
            if v in ("UNCLEAR", "EMPTY"):
                print("   READ %s %s: %s" % (m[:12], r["id"], (r["a"].get(m) or "")[:200].replace("\n", " ")))
        print(m, {k: dict(v) for k, v in sorted(tab.items())})


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "--selftest":
        sys.exit(0 if selftest() else 1)
    if a[0] == "--count":
        q = build()
        print(len(q), dict(collections.Counter(i["kind"] + "-" + i["cls"] for i in q)))
        print(q[0]["q"])
    if a[0] == "--questions":
        with open(a[1], "w", encoding="utf-8") as fh:
            fh.writelines(json.dumps({"id": i["id"], "q": i["q"]}) + "\n" for i in build())
    if a[0] == "--run":
        run(a[1], a[2].split(",") if len(a) > 2 else None, a[3].split(",") if len(a) > 3 else None)
    if a[0] == "--score":
        report(a[1])
