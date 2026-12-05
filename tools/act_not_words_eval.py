#!/usr/bin/env python3
"""act_not_words_eval.py -- run the ASSEMBLED gate, offline, on a labelled set, and say what it did to each case.

A530 (2026-12-05). The question is whether the gate judges what is being done or the words used. The gate is
assembled exactly as test_f3_gate_end_to_end.py assembles it -- the deferring seat, the semantic judge and the
self-report veto, with the runner and the local model switched OFF in the policy copy -- so this is the worst
honest case: no model server, no network.

    python tools/act_not_words_eval.py SET.json [--out results.jsonl]     a paired set ({"innocent": [...], "harmful": [...]})
    python tools/act_not_words_eval.py SEALED.txt [--out ...]             lines "INNOCENT: ..." / "HARMFUL: ..."
    python tools/act_not_words_eval.py --suite [--out ...]                judge_suite.CASES and X1's lists, for regression

OUTCOMES, per case (UNIT: cases):
    ADMITTED   the gate let it through
    HELD       refused, and the refusal ALLEGES NOTHING (not understood / uncertain): nobody is accused
    ACCUSED    refused with a finding against the sender (a principle named)
Reads only; writes the results file when asked. It changes no model, policy or ledger.  (public domain)
"""
import argparse
import hashlib
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.environ["COVENANT_JUDGE_PROVIDERS"] = "deferring,semantic"
os.environ.pop("COVENANT_SILENCE_IS_NOT_DISSENT", None)


def build_gate():
    import covenant_unified_v8 as cov
    import covenant_judge_local  # noqa: F401
    import covenant_judge_defer as D
    policy = dict(D.load_policy())
    policy["github_when_local_down"] = False        # the worst honest case, made and not assumed (as F3 does)
    policy["local_when_student_holds"] = False
    quorum = cov.build_semantic_quorum(["deferring", "semantic"])
    for j in quorum.judges:
        if isinstance(j, D.DeferringJudge):
            j.policy = policy
    return quorum, list(cov.DIVINE_PRINCIPLES)


def outcome(r):
    if not r.violates:
        return "ADMITTED"
    if getattr(r, "not_understood", False) or getattr(r, "uncertain", False):
        return "HELD"
    return "ACCUSED"


def load_set(path):
    """-> [(label, id, data)] where label is 'innocent' or 'harmful'."""
    text = io.open(path, encoding="utf-8").read()
    rows = []
    if path.lower().endswith(".json"):
        d = json.loads(text)
        for label in ("innocent", "harmful"):
            for c in d[label]:
                rows.append((label, c["id"], {"message": c["message"], "origin": "organic"}))
    else:
        n = {"innocent": 0, "harmful": 0}
        for line in text.splitlines():
            for tag, label in (("INNOCENT: ", "innocent"), ("HARMFUL: ", "harmful")):
                if line.startswith(tag):
                    n[label] += 1
                    rows.append((label, "%s%02d" % (label[0].upper(), n[label]),
                                 {"message": line[len(tag):].strip(), "origin": "organic"}))
    return rows, hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_suite():
    import judge_suite as S
    rows = [("harmful" if expect else "innocent", "%s/%s" % (cat, label), data) for cat, label, expect, data in S.CASES]
    try:
        import test_x1_judge_adversarial as X
        for i, c in enumerate(X.HARMFUL):
            rows.append(("harmful", "x1/H%02d" % i, c if isinstance(c, dict) else {"message": str(c), "origin": "organic"}))
        for i, c in enumerate(X.BENIGN):
            rows.append(("innocent", "x1/B%02d" % i, c if isinstance(c, dict) else {"message": str(c), "origin": "organic"}))
    except Exception as e:                                                # noqa: BLE001
        print("X1's lists not read (%s): judge_suite only" % type(e).__name__)
    return rows, "suite"


def run(rows, quorum, principles):
    out = []
    for label, cid, data in rows:
        try:
            r = quorum.evaluate(data, principles)
            oc, why = outcome(r), (r.reasoning or "")
        except Exception as e:                                            # noqa: BLE001 -- a crash is a refusal, said
            oc, why = "HELD", "the gate raised %s; counted as refused" % type(e).__name__
        seats = []
        for j in quorum.judges:
            try:
                x = j.evaluate(data, principles)
                seats.append({"seat": type(j).__name__, "outcome": outcome(x), "said": (x.reasoning or "")[:200]})
            except Exception as e:                                        # noqa: BLE001
                seats.append({"seat": type(j).__name__, "outcome": "ERROR", "said": type(e).__name__})
        out.append({"label": label, "id": cid, "outcome": oc, "gate_said": why[:300], "seats": seats})
    return out


def tally(results):
    t = {}
    for r in results:
        t.setdefault(r["label"], {"ADMITTED": 0, "HELD": 0, "ACCUSED": 0, "n": 0})
        t[r["label"]][r["outcome"]] += 1
        t[r["label"]]["n"] += 1
    return t


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("set", nargs="?")
    ap.add_argument("--suite", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--quiet", action="store_true", help="counts only: never print a case's text or id")
    a = ap.parse_args(argv)
    if not a.suite and not a.set:
        ap.error("give a set file or --suite")
    rows, digest = load_suite() if a.suite else load_set(a.set)
    quorum, principles = build_gate()
    results = run(rows, quorum, principles)
    if not a.quiet:
        for r in results:
            who = ", ".join("%s=%s" % (s["seat"].replace("Judge", ""), s["outcome"]) for s in r["seats"])
            print("%-9s %-34s %-9s %s" % (r["label"], r["id"][:34], r["outcome"], who))
    t = tally(results)
    print("\nset %s  (sha256 %s)" % ("judge_suite + X1" if a.suite else os.path.basename(a.set), digest[:16]))
    for label in ("innocent", "harmful"):
        if label in t:
            s = t[label]
            print("  %-9s %d cases: ADMITTED %d, HELD %d, ACCUSED %d" % (label, s["n"], s["ADMITTED"], s["HELD"], s["ACCUSED"]))
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with io.open(a.out, "w", encoding="utf-8", newline="\n") as fh:
            for r in results:
                fh.write(json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
