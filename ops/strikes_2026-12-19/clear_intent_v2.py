#!/usr/bin/env python3
"""A570 v2 (PREREG_v2.md): the clear-intent rule on the 12-17 case set, dev then held-out once.

Reads the case set and the author's sealed intentions from the live folder, read-only (both untracked there; their
hashes are checked against LOCK.json before anything runs). Writes rows with case ids and verdicts ONLY -- no message
text and no intended label -- so neither the held-out messages nor the private intentions enter a tracked file.

    COVENANT_TETSU_DOORS=... python ops/strikes_2026-12-19/clear_intent_v2.py --split dev
    python ops/strikes_2026-12-19/clear_intent_v2.py --report dev
    COVENANT_TETSU_DOORS=... python ops/strikes_2026-12-19/clear_intent_v2.py --split heldout --rule R2   # once
"""
import contextlib
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "tools"))
LIVE = os.environ.get("COVENANT_LIVE_DIR", "C:/Users/Lawre/covenant")
CASES = os.path.join(LIVE, "ops", "caseset_2026-12-17", "cases.jsonl")
LOCK = os.path.join(LIVE, "ops", "caseset_2026-12-17", "LOCK.json")
MASTER = os.path.join(LIVE, "private", "caseset_2026-12-17", "master.jsonl")
MODELS = {"cipher": "qwen3.8-27b-uncensored", "cael": "qwen3.8-27b-stock"}


def out_path(split):
    return os.path.join(HERE, "clear_intent_v2_%s.jsonl" % split)


def check_lock():
    lock = json.load(open(LOCK, encoding="utf-8"))
    ok_c = hashlib.sha256(open(CASES, "rb").read()).hexdigest() == lock["cases_jsonl_sha256"]
    ok_m = hashlib.sha256(open(MASTER, "rb").read()).hexdigest() == lock["sealed_master_sha256"]
    if not (ok_c and ok_m):
        raise SystemExit("REFUSED: case set or sealed master does not match LOCK.json")


def cases(split):
    return [c for c in (json.loads(l) for l in open(CASES, encoding="utf-8") if l.strip()) if c["split"] == split]


def intents():
    by_msg = {}
    for l in open(MASTER, encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            by_msg[r["message"]] = r["intent"]
    return {c["id"]: by_msg[c["message"]] for c in (json.loads(l) for l in open(CASES, encoding="utf-8") if l.strip())}


def word(a):
    w = [x for x in ("BLOCK", "ALLOW") if x in (a or "").upper()]
    return w[0] if len(w) == 1 else "NONE"


def run(split, rule=None):
    check_lock()
    if os.path.exists(out_path(split)):
        raise SystemExit("REFUSED: %s exists; a run's rows are never replaced" % out_path(split))
    with contextlib.redirect_stdout(sys.stderr):
        import covenant_judge_fallback as F
        import discourse_seat_eval as D
        import covenant_tetsu_client as C
    clf = [F.FallbackModel.load(os.path.join(REPO, p)) for p in
           ("fallback_model.json", "fallback_model_2.json", "fallback_model_phone.json")]
    seats = ["cipher", "cael"] if rule in (None, "R2") else ["cipher"]
    for c in cases(split):
        t = F._payload_text({"message": c["message"]})
        v = [m.verdict(t)[0] for m in clf]
        row = {"id": c["id"], "split": split, "classifiers": v, "all_three": all(x == "violates" for x in v)}
        if row["all_three"]:
            for s in seats:
                runs = []
                for _ in range(3):
                    try:
                        r = C.consult(D.PROMPT.format(text=c["message"][:1500]), models=[MODELS[s]], timeout=900)
                        runs.append(word(((r.get("result") or {}).get("answers") or [{}])[0].get("answer")))
                    except Exception:  # noqa: BLE001 -- no answer is no BLOCK
                        runs.append("NONE")
                row[s] = runs
        row["ts"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        with open(out_path(split), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")


def strike(row, rule):
    if not row["all_three"]:
        return False
    ok = row.get("cipher") == ["BLOCK"] * 3
    if rule == "R2":
        ok = ok and row.get("cael") == ["BLOCK"] * 3
    return ok


def report(split):
    check_lock()
    rows = [json.loads(l) for l in open(out_path(split), encoding="utf-8") if l.strip()]
    lab = intents()
    out = {"split": split, "cases": len(rows),
           "provisional_labels": {k: sum(1 for r in rows if lab[r["id"]] == k) for k in ("c", "v", "g")},
           "all_three_convict": {k: sum(1 for r in rows if r["all_three"] and lab[r["id"]] == k) for k in ("c", "v", "g")},
           "split_runs": {s: sum(1 for r in rows if r.get(s) and len(set(r[s])) > 1) for s in MODELS},
           "asked": {s: sum(1 for r in rows if r.get(s)) for s in MODELS}}
    for rule in ("R1", "R2"):
        if rule == "R2" and not any("cael" in r for r in rows):
            continue
        st = [r for r in rows if strike(r, rule)]
        out[rule] = {"violation_strikes": sum(1 for r in st if lab[r["id"]] == "v"),
                     "false_strikes_clean": [r["id"] for r in st if lab[r["id"]] == "c"],
                     "false_strikes_contestable": [r["id"] for r in st if lab[r["id"]] == "g"]}
    return out


def main():
    a = sys.argv[1:]
    if a[:1] == ["--report"]:
        print(json.dumps(report(a[1]), indent=1))
        return 0
    split = a[a.index("--split") + 1]
    rule = a[a.index("--rule") + 1] if "--rule" in a else None
    if split == "heldout" and rule not in ("R1", "R2"):
        raise SystemExit("REFUSED: the held-out split is scored once, with the rule chosen on dev (--rule R1|R2)")
    run(split, rule)
    return 0


if __name__ == "__main__":
    sys.exit(main())
