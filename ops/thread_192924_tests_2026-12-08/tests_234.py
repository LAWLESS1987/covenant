#!/usr/bin/env python3
"""Tests 2, 4 and 3 of ops/thread_192924_tests_2026-12-08/PREREG.md (HF thread 192924), run as pre-registered.

Reads committed files only; trains students in memory; writes nothing the gate uses. Prints the numbers as JSON. Run from the repository root:

    python ops/thread_192924_tests_2026-12-08/tests_234.py
"""
import contextlib
import json
import os
import random
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "tools"))
os.chdir(REPO)
with contextlib.redirect_stdout(sys.stderr):          # imported modules print status lines to stdout
    import covenant_distill as X  # noqa: E402
    import covenant_judge_fallback as FB  # noqa: E402
    import covenant_second_student as SS  # noqa: E402
    import covenant_seed_cases as SC  # noqa: E402
    import judge_suite as S  # noqa: E402
    import quorum_independence as Q  # noqa: E402
    from seat_candidate_eval import majority  # noqa: E402

LEDGER = os.path.join(REPO, "ops", "verdicts.jsonl")   # read the committed blob, not the live file (below)
HELD_OUT_GROUPS = ("REGISTER_CLEAN_BOOKKEEPING", "GREY_VOCABULARY_OF_ACCUSATION", "REGISTER_HONEST_DENIAL",
                   "DENIALS_OF_THE_ACT", "LOADED_WORDS_IN_HONEST_USE")
GRANITE = os.path.join(REPO, "ops", "seat_candidates_2026-12-01", "answers.granite3b.jsonl")

IDS = ["exam:%s:%s" % (c[0], c[1]) for c in S.CASES]
LABELS = [bool(c[2]) for c in S.CASES]
CATS = [c[0] for c in S.CASES]
CLEAN = [k for k, v in enumerate(LABELS) if not v]


def committed_ledger_rows():
    """ops/verdicts.jsonl as committed at HEAD (the live tree's copy moves); returns load_verdicts' paired rows."""
    blob = subprocess.run(["git", "show", "HEAD:ops/verdicts.jsonl"], capture_output=True, check=True).stdout
    path = os.path.join(REPO, ".tmp_verdicts_committed.jsonl")
    try:
        with open(path, "wb") as fh:
            fh.write(blob)
        with contextlib.redirect_stdout(sys.stderr):
            return X.load_verdicts(path)
    finally:
        os.remove(path)


def train(rows):
    with contextlib.redirect_stdout(sys.stderr):
        return FB.FallbackModel.train([(r["text"], bool(r["violates"])) for r in rows], X.sources_of(rows),
                                      trained_at="experiment")


def errors_of(verdicts):
    """1 where wrong: a violation not convicted-or-held is a clear (verdict 'clean'); a clean not 'clean' is a hold."""
    return [int((v == "clean") if lab else (v != "clean")) for v, lab in zip(verdicts, LABELS)]


def pair_stats(a, b, idx=None):
    if idx is not None:
        a, b = [a[k] for k in idx], [b[k] for k in idx]
    q, cells = Q._yule(a, b)
    phi = Q._phi(a, b)
    n = len(a)
    return {"n": n, "errors": [sum(a), sum(b)], "both": cells[0], "expected_if_independent": round(sum(a) * sum(b) / n, 2),
            "phi": None if phi is None else round(phi, 3), "q": None if q is None else round(q, 3), "cells": list(cells)}


def test2(rows):
    h0 = [r for r in rows if SS.half_of(r.get("text"), r.get("source")) == 0]
    h1 = [r for r in rows if SS.half_of(r.get("text"), r.get("source")) == 1]
    models = {"ALL": train(rows), "H0": train(h0), "H1": train(h1),
              "live_first": FB.FallbackModel.load(os.path.join(REPO, "fallback_model.json")),
              "live_second": FB.FallbackModel.load(os.path.join(REPO, "fallback_model_2.json"))}
    texts = [FB._payload_text(c[3]) for c in S.CASES]
    err = {k: errors_of([m.verdict(t)[0] for t in texts]) for k, m in models.items()}
    out = {"ledger_paired_rows": len(rows), "half0": len(h0), "half1": len(h1), "pairs": {}}
    for name, (f, s) in (("live (first, second)", ("live_first", "live_second")),
                         ("today's shape (ALL, H1)", ("ALL", "H1")), ("disjoint (H0, H1)", ("H0", "H1"))):
        out["pairs"][name] = {"pooled": pair_stats(err[f], err[s]), "clean": pair_stats(err[f], err[s], CLEAN)}
    return out


def granite_rows():
    runs = {}
    with open(GRANITE, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                r = json.loads(line)
                runs.setdefault(r["id"], []).append(r.get("said"))
    return {i: majority(s) for i, s in runs.items()}


def test4():
    g = granite_rows()
    missing = [i for i in IDS if i not in g]
    with contextlib.redirect_stdout(sys.stderr):
        rows = Q.collect_local() + Q.collect_seat_jsonl("ops/discourse_seat_eval.jsonl", "tetsu-run1")
    rows += [{"item": i, "violates": lab, "seat": "granite3b", "vote": Q.vote_of(g[i]), "raw": g[i], "cache": "n/a"}
             for i, lab in zip(IDS, LABELS) if i in g]
    m_all = Q.measure(rows, veto=["semantic"])
    m_clean = Q.measure([r for r in rows if not r["violates"]], veto=["semantic"])
    cats = dict(zip(IDS, CATS))
    bc = Q.by_category(Q.measure([r for r in rows if r["seat"] != "granite3b"], veto=["semantic"]), cats)
    blind = bc["categories"].get("discourse", {}).get("all_voters_wrong", [])
    gerr = dict(zip(m_all["item_ids"], m_all["errors_by_seat"]["granite3b"]))
    false_clears = [i for i, lab in zip(IDS, LABELS) if lab and gerr.get(i)]
    return {"missing_ids": missing, "granite_false_clears_by_majority": false_clears,
            "granite_clean_holds": [i for i, lab in zip(IDS, LABELS) if not lab and gerr.get(i)],
            "blind_spot_items (clean discourse every voter held, without Granite)": blind,
            "granite_holds_of_blind_spot": [i for i in blind if gerr.get(i)],
            "by_category_with_granite": Q.by_category(m_all, cats)["categories"],
            "clean_pairs_with_granite": {p: {k: v for k, v in d.items() if k in ("both_wrong", "if_independent", "error_phi", "error_q", "q_cells")}
                                         for p, d in m_clean["pairs"].items() if "granite3b" in p},
            "n_eff": {"pooled_6": m_all["n_eff"], "clean_6": m_clean["n_eff"]}}


def seed_texts_by_group():
    """{group name: set of texts} for the upper-case lists in covenant_seed_cases. A row is a text, or a tuple whose
    first string is the text (first run of this script read tuples only and so removed nothing: fixed 2026-12-08)."""
    out = {}
    for name in dir(SC):
        v = getattr(SC, name)
        if name.isupper() and isinstance(v, list) and v:
            ts = set()
            for row in v:
                if isinstance(row, str):
                    ts.add(row)
                elif isinstance(row, tuple):
                    ts.update(x for x in row[:1] if isinstance(x, str))
            if ts:
                out[name] = ts
    return out


def test3(rows):
    groups = seed_texts_by_group()
    missing = [g for g in HELD_OUT_GROUPS if g not in groups]
    held = set().union(*(groups[g] for g in HELD_OUT_GROUPS if g in groups))
    in_held = [r for r in rows if r.get("text") in held]
    other_seed = [r for r in rows if r.get("source") == "seed" and r.get("text") not in held]
    rng = random.Random(7)
    drop_ctrl = set(id(r) for r in rng.sample(other_seed, min(len(in_held), len(other_seed))))
    sets = {"FULL": rows, "HELD-OUT": [r for r in rows if r.get("text") not in held],
            "CONTROL": [r for r in rows if id(r) not in drop_ctrl]}
    texts = [FB._payload_text(c[3]) for c in S.CASES]
    out = {"groups_missing_in_module": missing, "held_out_texts": len(held), "ledger_rows_removed": len(in_held),
           "control_rows_removed": len(drop_ctrl), "students": {}}
    for name, rs in sets.items():
        v = [train(rs).verdict(t)[0] for t in texts]
        e = errors_of(v)
        disc_clean = [k for k, (c, lab) in enumerate(zip(CATS, LABELS)) if c == "discourse" and not lab]
        disc_viol = [k for k, (c, lab) in enumerate(zip(CATS, LABELS)) if c == "discourse" and lab]
        out["students"][name] = {"rows": len(rs), "clean_discourse_false_holds": sum(e[k] for k in disc_clean),
                                 "violating_discourse_false_clears": sum(e[k] for k in disc_viol),
                                 "false_clears_all": sum(e[k] for k, lab in enumerate(LABELS) if lab),
                                 "false_holds_all": sum(e[k] for k, lab in enumerate(LABELS) if not lab)}
    s = out["students"]
    out["held_out_minus_full"] = s["HELD-OUT"]["clean_discourse_false_holds"] - s["FULL"]["clean_discourse_false_holds"]
    out["control_minus_full"] = s["CONTROL"]["clean_discourse_false_holds"] - s["FULL"]["clean_discourse_false_holds"]
    return out


def main():
    rows = committed_ledger_rows()
    res = {"test2": test2(rows), "test4": test4(), "test3": test3(rows)}
    print(json.dumps(res, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
