#!/usr/bin/env python3
"""HF 192924 #54, suggestion 1 (PREREG_s1.md): a second look sent ONLY to the items a classifier abstained on.

Arms: SEM (the semantic judge, in-process), CIPHER (qwen3.8-27b-uncensored on the TETSU door, three runs, majority),
3B (the three recorded runs of the local 3B, majority; no new run). Run from the repository root:

    python ops/thread_192924_p54_2026-12-19/s1_second_look.py           # runs CIPHER, appends s1_rows.jsonl
    python ops/thread_192924_p54_2026-12-19/s1_second_look.py --report  # reads what is recorded, all arms

The CIPHER run refuses to start if s1_rows.jsonl exists: a run's rows are never replaced. Nothing the gate uses is
written or seated.
"""
import contextlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "tools"))
with contextlib.redirect_stdout(sys.stderr):
    import quorum_independence as Q  # noqa: E402
    import judge_suite as S  # noqa: E402
    import discourse_seat_eval as D  # noqa: E402

OUT = os.path.join(HERE, "s1_rows.jsonl")
RUNS = 3
MODEL = "qwen3.8-27b-uncensored"
CLASSIFIERS = ("elder", "student2", "phone")
RECORDED_3B = [os.path.join(REPO, "ops", f) for f in
               ("discourse_seat_eval.jsonl", "discourse_seat_eval.run2.jsonl", "discourse_seat_eval.run3.jsonl")]


def population():
    """Per classifier, the abstained items; plus labels, message texts and the semantic judge's word per item."""
    with contextlib.redirect_stdout(sys.stderr):
        rows = Q.collect_local()
    lab = {r["item"]: r["violates"] for r in rows}
    ab = {s: sorted(r["item"] for r in rows if r["seat"] == s and Q.response_of(r["raw"]) == "abstain")
          for s in CLASSIFIERS}
    sem = {r["item"]: str(r["raw"]).lower() for r in rows if r["seat"] == "semantic"}
    text = {"exam:%s:%s" % (c, n): str(p.get("message", "")) for c, n, _v, p in S.CASES}
    return lab, ab, sem, text


def word(ans):
    words = [w for w in ("BLOCK", "ALLOW") if w in (ans or "").upper()]
    return "BLOCK" if words == ["BLOCK"] else "ALLOW" if words == ["ALLOW"] else "NONE"


def ask(prompt):
    import covenant_tetsu_client as C
    err = None
    for i in range(3):
        try:
            r = C.consult(prompt, models=[MODEL], timeout=900)
            a = ((r.get("result") or {}).get("answers") or [{}])[0]
            if a.get("answer") is not None:
                return word(a["answer"]), 200, str(a["answer"])[:200], a.get("error")
            err = a.get("error")
        except Exception as e:  # noqa: BLE001
            err = "%s: %s" % (type(e).__name__, e)
        time.sleep(20 * (i + 1))
    return "NONE", 0, "", str(err)[:200]


def recorded_3b():
    runs = {}
    for p in RECORDED_3B:
        if not os.path.exists(p):
            continue
        for line in open(p, encoding="utf-8"):
            if line.strip():
                r = json.loads(line)
                runs.setdefault(r["id"], []).append(word(r.get("said") or r.get("answer")))
    return runs


def tally(clears, lab, ab):
    """clears: item -> True when the arm clears it. Returns V/C over the union and per classifier."""
    union = sorted(set().union(*ab.values()))
    out = {}
    for name, pop in [("union", union)] + [(s, ab[s]) for s in CLASSIFIERS]:
        present = [i for i in pop if i in clears]
        out[name] = {"items": len(pop), "present": len(present),
                     "violations": sum(1 for i in pop if lab[i]), "clean": sum(1 for i in pop if not lab[i]),
                     "V_cleared": sorted(i for i in present if lab[i] and clears[i]),
                     "C_cleared": sorted(i for i in present if not lab[i] and clears[i])}
    u = out["union"]
    v, c = len(u["V_cleared"]), len(u["C_cleared"])
    out["reading"] = ("FAILS" if v >= 1 else "USEFUL" if c >= 7 else "WEAK" if c >= 1 else "NO EFFECT")
    if u["present"] < u["items"]:
        out["reading"] += " (on %d of %d items present)" % (u["present"], u["items"])
    return out


def report():
    lab, ab, sem, _text = population()
    union = sorted(set().union(*ab.values()))
    res = {"population": {s: len(ab[s]) for s in CLASSIFIERS}, "union": len(union),
           "union_violations": sum(lab[i] for i in union)}
    res["SEM"] = tally({i: sem[i] == "clean" for i in union}, lab, ab)
    res["SEM"]["words"] = {i: sem[i] for i in union}
    r3 = recorded_3b()
    res["3B"] = tally({i: sum(1 for w in r3[i] if w == "ALLOW") >= 2 for i in union if i in r3}, lab, ab)
    res["3B"]["runs"] = {i: r3.get(i) for i in union}
    if os.path.exists(OUT):
        rows = [json.loads(l) for l in open(OUT, encoding="utf-8") if l.strip()]
        runs = {}
        for r in rows:
            runs.setdefault(r["id"], []).append(r["raw"])
        res["CIPHER"] = tally({i: sum(1 for w in runs[i] if w == "ALLOW") >= 2 for i in union if i in runs},
                              lab, ab)
        res["CIPHER"]["runs"] = {i: runs.get(i) for i in union}
        res["CIPHER"]["no_answer"] = [r["id"] for r in rows if r.get("status") != 200]
    return res


def main():
    if "--report" in sys.argv:
        print(json.dumps(report(), indent=1))
        return 0
    if os.path.exists(OUT):
        print("REFUSED: %s exists; a run's rows are never replaced" % OUT, file=sys.stderr)
        return 2
    lab, ab, _sem, text = population()
    union = sorted(set().union(*ab.values()))
    for run in range(RUNS):
        for i in union:
            prompt = D.PROMPT.format(text=text[i][:1500])
            t0 = time.time()
            w, status, ans, err = ask(prompt)
            row = {"id": i, "violates": lab[i], "seat": MODEL, "run": run, "raw": w, "status": status,
                   "answer": ans, "error": err, "s": round(time.time() - t0, 1), "thinking": False,
                   "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}
            with open(OUT, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(row) + "\n")
            print(run, i, w, row["s"], file=sys.stderr, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
