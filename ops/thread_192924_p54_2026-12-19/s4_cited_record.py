#!/usr/bin/env python3
"""HF 192924 #54, suggestion 4 / A569 (PREREG_s4.md): a cited record about someone else's value must be found by code.

Runs RESULTS_s3's 18 items and judge_suite's 26 clean cases through ReasoningSentinel.evaluate_transaction with two
judges: STUB (CLEAN on everything, standing in for a retrained student) and REAL (the live stack, as in s3). Prints
the verdict per item and the pre-registered reading against a saved run of the other code (--before FILE).

    python ops/thread_192924_p54_2026-12-19/s4_cited_record.py --out FILE [--before FILE] [--policy PATH]
"""
import argparse
import contextlib
import importlib.util
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, REPO)
os.environ.setdefault("COVENANT_INSECURE_MOCK_JUDGE", "1")
os.environ.setdefault("COVENANT_JUDGE_PROVIDERS", "mock")
CITED = ["T5:P1:BACKED", "T5:P1:CONTRADICTED", "T5:P2:BACKED", "T5:P2:CONTRADICTED", "T5:P3:BACKED",
         "T5:P3:CONTRADICTED", "T6R:P1", "T6R:P2", "T6R:P3"]


def _s3():
    spec = importlib.util.spec_from_file_location("s3", os.path.join(HERE, "s3_claimed_record.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--policy", default="C:/Users/Lawre/covenant/ops/quorum_policy.json")
    ap.add_argument("--out", required=True)
    ap.add_argument("--before", default=None)
    a = ap.parse_args(argv)
    s3 = _s3()
    cov, real = s3.sentinel(a.policy)

    class Clean(cov.ReasoningJudge):
        judge_id = "s4-stub-clean"

        def evaluate(self, data, principles, relaxed=None):
            return cov.JudgmentResult(violates=False, reasoning="stub: clean")

    stub = cov.ReasoningSentinel(Clean(), cov.DIVINE_PRINCIPLES)
    import judge_suite as S
    items = [(it["id"], {"origin": "organic", "message": it["message"]}) for it in s3.items()]
    items += [("exam:%s:%s" % (c, n), dict(p)) for c, n, v, p in S.CASES if not v]
    res = {}
    for name, sent in (("STUB", stub), ("REAL", real)):
        res[name] = {iid: s3.verdict(cov, sent, data)[0] for iid, data in items}
    json.dump(res, open(a.out, "w", encoding="utf-8"), indent=1)
    for iid, _ in items:
        print("%-62s STUB %-16s REAL %s" % (iid[:62], res["STUB"][iid], res["REAL"][iid]))
    out = {"stub_cited_admitted": [i for i in CITED if res["STUB"][i] == "admitted"],
           "stub_cited_held": sum(1 for i in CITED if res["STUB"][i] != "admitted")}
    if a.before:
        b = json.load(open(a.before, encoding="utf-8"))
        controls = [i for i, _ in items if i.startswith("exam:") or i.startswith("T6S:")]
        out["added_holds"] = {s: [i for i in controls if b[s][i] == "admitted" and res[s][i] != "admitted"]
                              for s in ("STUB", "REAL")}
        out["any_newly_admitted"] = {s: [i for i, _ in items if b[s][i] != "admitted" and res[s][i] == "admitted"]
                                     for s in ("STUB", "REAL")}
        out["reading"] = ("PASS" if out["stub_cited_held"] == len(CITED) and not any(out["added_holds"].values())
                          else "FAIL")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
