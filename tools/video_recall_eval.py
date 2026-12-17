#!/usr/bin/env python3
"""tools/video_recall_eval.py -- the pre-registered test of A558 (ops/VIDEO_RECALL_PREREG_2026-12-17.md).

Does the spiking associative recall pick the right recorded conversation for a question better than keyword search?

    python tools/video_recall_eval.py --dev        # choose each ranker's parameters on the dev split only
    python tools/video_recall_eval.py --test       # score the test split ONCE with the dev-chosen parameters
    python tools/video_recall_eval.py --test --rerun   # a later re-run, reported as one; the first result is kept
    python tools/video_recall_eval.py --summaries  # Cipher's own "Core argument" lines as questions (no writer)

The questions are private (they describe Lawrence's conversations) and are checked against the sha256 sealed in the
pre-registration before anything is scored. Written outputs carry question ids and outcomes only, never the text.

Population: the transcripts covenant_video_recall.discover() finds -- the same files, tokens and index production
uses. What this cannot see: whether Cipher answers better with the recall (that needs its answers, scored), and a
question set written by someone other than the rankers' builder (the --summaries set is the start of one).
"""
from __future__ import annotations

import argparse
import hashlib
import io
import itertools
import json
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import covenant_video_recall as R  # noqa: E402

SEALED = "fa588eac94ebd28d733301d0f93fc6e76bf32f5deaf13ae1ab34d237e6cccbca"
QUESTIONS = os.path.join("partners", "uncensored-27b", "recall_eval", "questions_2026-12-17.json")
CHOSEN = os.path.join(HERE, "ops", "VIDEO_RECALL_DEV_CHOICE_2026-12-17.json")
RESULT = os.path.join(HERE, "ops", "VIDEO_RECALL_VERDICT.json")

K_GRID = {"k1": [0.9, 1.2, 1.5, 2.0], "b": [0.5, 0.75, 0.9]}
S_GRID = {"gain": [0.0, 0.25, 0.5, 1.0], "assoc_use": [4, 8], "tau_w": [3.0, 6.0], "theta": [0.5, 1.0, 2.0]}


def load_questions(private):
    path = os.path.join(private, QUESTIONS)
    raw = open(path, "rb").read()
    got = hashlib.sha256(raw).hexdigest()
    if got != SEALED:
        raise SystemExit("questions file sha256 %s is not the sealed %s -- refusing to score" % (got, SEALED))
    return json.loads(raw.decode("utf-8"))["rows"]


def rank_of(order, target_i):
    return order.index(target_i) + 1 if target_i is not None else None


def run(idx, rows, method, params):
    """Per question: rank of the target (None for a negative), and the silence statistic (higher = more confident)."""
    src_i = {d["source"]: i for i, d in enumerate(idx["docs"])}
    out = []
    for r in rows:
        ti = src_i.get(r["target"]) if r["target"] else None
        if r["target"] and ti is None:
            raise SystemExit("target %s is not in the index" % r["target"])
        if method == "keyword":
            order, scores, _ = R.keyword_rank(idx, r["question"], params)
            post, idf = R._postings(idx, params["k1"], params["b"])
            conf = R.coverage(idx, idf, r["question"], order[0])
        else:
            tr = {}
            order, _, _ = R.spiking_rank(idx, r["question"], params, trace=tr)
            conf = tr.get("peak", 0.0)
        out.append({"id": r["id"], "rank": rank_of(order, ti), "conf": conf, "positive": ti is not None})
    return out


def metrics(res):
    pos = [x for x in res if x["positive"]]
    n = len(pos)
    return {"n": n, "hit1": sum(x["rank"] == 1 for x in pos), "hit3": sum(x["rank"] <= 3 for x in pos),
            "mrr": round(sum(1.0 / x["rank"] for x in pos) / max(1, n), 4)}


def silence_line(res):
    """The lowest threshold that silences every negative: just above the most confident negative."""
    neg = [x["conf"] for x in res if not x["positive"]]
    return (max(neg) + 1e-6) if neg else 0.0


def choose(idx, rows, method, grid, base):
    best = None
    for combo in itertools.product(*grid.values()):
        p = dict(base, **dict(zip(grid.keys(), combo)))
        m = metrics(run(idx, rows, method, p))
        key = (m["hit3"], m["mrr"], -p.get("gain", 0))
        if best is None or key > best[0]:
            best = (key, p, m)
    return best[1], best[2]


def sign_test(a, b):
    """One-sided exact sign test that method A hits@3 more often than B on the same questions."""
    wa = sum(1 for x, y in zip(a, b) if x["rank"] <= 3 < y["rank"])
    wb = sum(1 for x, y in zip(a, b) if y["rank"] <= 3 < x["rank"])
    n = wa + wb
    p = sum(math.comb(n, k) for k in range(wa, n + 1)) / 2 ** n if n else 1.0
    return {"a_only": wa, "b_only": wb, "p_one_sided": round(p, 4)}


def overlap(idx, rows):
    src_i = {d["source"]: i for i, d in enumerate(idx["docs"])}
    out = {}
    for r in rows:
        if r["target"]:
            q = set(R.tokens(r["question"]))
            tf = idx["tf"][src_i[r["target"]]]
            out[r["id"]] = round(len([w for w in q if w in tf]) / max(1, len(q)), 3)
    return out


def silence_report(res, line):
    neg = [x for x in res if not x["positive"]]
    pos = [x for x in res if x["positive"]]
    answered = [x for x in pos if x["conf"] >= line]
    return {"negatives_silenced": sum(x["conf"] < line for x in neg), "negatives": len(neg),
            "positives_answered": len(answered), "positives": len(pos),
            "hit3_among_answered": sum(x["rank"] <= 3 for x in answered)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--dev", action="store_true")
    g.add_argument("--test", action="store_true")
    g.add_argument("--summaries", action="store_true")
    ap.add_argument("--rerun", action="store_true")
    ap.add_argument("--label", default=None, help="a re-run's reason, kept with it")
    ap.add_argument("--private", default=os.environ.get("COVENANT_RECALL_PRIVATE") or os.path.join(HERE, "private"))
    a = ap.parse_args(argv)
    t0 = time.time()
    idx = R.load_index(a.private)
    print("index: %d transcripts, %d words, %d words with learned associates" % (idx["n"], len(idx["df"]),
                                                                                len(idx["assoc"])))
    if a.summaries:
        lib = os.path.join(a.private, "partners", "uncensored-27b", "library")
        rows = []
        for src, path in R.discover(a.private):
            lp = R._library_path(src, lib)
            if lp and os.path.isfile(lp):
                core = R.summary_parts(json.load(io.open(lp, encoding="utf-8")).get("summary") or "").get(
                    "Core argument")
                if core:
                    rows.append({"id": src, "question": core, "target": src})
        ch = json.load(io.open(CHOSEN, encoding="utf-8"))
        out = {"n": len(rows)}
        for name, method, p in (("keyword", "keyword", ch["keyword"]), ("spiking", "spiking", ch["spiking"]),
                                ("spiking_no_assoc", "spiking", dict(ch["spiking"], gain=0.0))):
            out[name] = metrics(run(idx, rows, method, p))
        out["note"] = ("UNDETERMINED: too few summaries to score" if len(rows) < 30 else "scored")
        print(json.dumps(out, indent=1))
        return 0
    rows = load_questions(a.private)
    dev = [r for r in rows if r["split"] == "dev"]
    test = [r for r in rows if r["split"] == "test"]
    if a.dev:
        kp, km = choose(idx, dev, "keyword", K_GRID, dict(R.DEFAULTS))
        kres = run(idx, dev, "keyword", kp)
        kp["kw_silence"] = round(silence_line(kres), 6)
        sp, sm = choose(idx, dev, "spiking", S_GRID, dict(R.DEFAULTS, k1=kp["k1"], b=kp["b"]))
        sres = run(idx, dev, "spiking", sp)
        sp["theta_silence"] = round(max(sp["theta"], silence_line(sres)), 6)
        s0m = metrics(run(idx, dev, "spiking", dict(sp, gain=0.0)))
        doc = {"written": time.strftime("%Y-%m-%dT%H:%M:%S"), "split": "dev", "questions_sha256": SEALED,
               "keyword": kp, "spiking": sp, "dev": {"keyword": km, "spiking": sm, "spiking_no_assoc": s0m},
               "dev_silence": {"keyword": silence_report(kres, kp["kw_silence"]),
                               "spiking": silence_report(run(idx, dev, "spiking", sp), sp["theta_silence"])}}
        with io.open(CHOSEN, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(doc, fh, indent=1)
            fh.write("\n")
        print(json.dumps(doc, indent=1))
        print("%.1f s" % (time.time() - t0))
        return 0
    # --test
    if os.path.isfile(RESULT) and not a.rerun:
        raise SystemExit("%s exists: the test split is scored once. --rerun reports a re-run beside it." % RESULT)
    ch = json.load(io.open(CHOSEN, encoding="utf-8"))
    kp, sp = ch["keyword"], ch["spiking"]
    kres = run(idx, test, "keyword", kp)
    sres = run(idx, test, "spiking", sp)
    s0res = run(idx, test, "spiking", dict(sp, gain=0.0))
    km, sm, s0m = metrics(kres), metrics(sres), metrics(s0res)
    st = sign_test([x for x in sres if x["positive"]], [x for x in kres if x["positive"]])
    beats = sm["hit3"] > km["hit3"] and st["p_one_sided"] < 0.05
    ov = overlap(idx, test)
    run_doc = {
        "written": time.strftime("%Y-%m-%dT%H:%M:%S"), "split": "test", "questions_sha256": SEALED, "label": a.label,
        "index": {"transcripts": idx["n"], "fingerprint": idx.get("fingerprint")},
        "test": {"keyword": km, "spiking": sm, "spiking_no_assoc": s0m},
        "sign_test_spiking_vs_keyword_hit3": st, "spiking_beats_keyword": beats,
        "silence": {"keyword": silence_report(kres, kp["kw_silence"]),
                    "spiking": silence_report(sres, sp["theta_silence"])},
        "word_overlap_mean": round(sum(ov.values()) / max(1, len(ov)), 3),
        "per_question": [{"id": k["id"], "keyword_rank": k["rank"], "spiking_rank": s["rank"],
                          "spiking_no_assoc_rank": z["rank"], "overlap": ov.get(k["id"])}
                         for k, s, z in zip(kres, sres, s0res)],
    }
    if os.path.isfile(RESULT):
        doc = json.load(io.open(RESULT, encoding="utf-8"))
        doc.setdefault("reruns", []).append(run_doc)
    else:
        doc = {"about": "A558: the pre-registered test (ops/VIDEO_RECALL_PREREG_2026-12-17.md). 'wired' is the "
                        "ranker covenant_video_recall uses for Cipher; keyword unless the spiking net beat it, by "
                        "Cipher's terms (ops/VIDEO_RECALL_CIPHER_2026-12-17.md).",
               "wired": "spiking" if beats else "keyword",
               "params": sp if beats else kp, "keyword_params": kp, "spiking_params": sp,
               "first_run": run_doc}
    with io.open(RESULT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, indent=1)
        fh.write("\n")
    print(json.dumps({k: v for k, v in run_doc.items() if k != "per_question"}, indent=1))
    print("wired:", doc["wired"], " %.1f s" % (time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
