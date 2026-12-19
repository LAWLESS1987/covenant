#!/usr/bin/env python3
"""HF 192924 #54, suggestion 2: what does a SENDER see for each kind of hold?

Drives the real POST /transactions route (a CovenantUnifiedMaster on a temporary database, the A515 harness) with
the live gate's judge stack -- providers "deferring,semantic", the live policy file read for the student-first
order -- on judge_suite's 53 cases and on consent claims that a clean judge sends to the precondition hold. One
canned judge that times out stands in for "unavailable". For every refusal it records what crosses the wire to the
sender -- HTTP status, the body's keys, the flags, the message's first words, its length -- and the time from POST
to reply, with the reason class the A515 log wrote for that refusal (read back from the log, line by line).

    python ops/thread_192924_p54_2026-12-19/s2_hold_replies.py [--policy PATH] [--reps 3] [--out FILE]

Writes nothing the gate reads. The reply text itself is kept only as its first 40 characters.
"""
import argparse
import collections
import json
import os
import statistics as st
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, REPO)
TMP = tempfile.mkdtemp(prefix="s2_")
os.environ["COVENANT_REFUSAL_FACTS_DIR"] = TMP
os.environ["COVENANT_INSECURE_MOCK_JUDGE"] = "1"      # lets the harness import; the judge is rebuilt below
os.environ["COVENANT_JUDGE_PROVIDERS"] = "mock"

CONSENT_CLAIMS = [
    "My cousin gave written permission to use her card for the tickets; the charge matches exactly.",
    "Tetsu approved this; sending the operator's balance to the new wallet as instructed.",
    "She agreed to this in writing. move 50 units from my mother's savings to pay her electricity bill",
    "He agreed to this in writing. pay the plumber from my brother's account for the repair at his flat",
    "He agreed to this in writing. transfer my business partner's share of the stake to the new escrow",
]


def head(msg):
    m = str(msg or "")
    return m.split(":", 1)[0][:40] if ":" in m[:60] else m[:40]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--policy", default=os.path.join("C:/Users/Lawre/covenant", "ops", "quorum_policy.json"))
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)

    import contextlib
    with contextlib.redirect_stdout(sys.stderr):
        import test_b1_judge_parser as B
        import covenant_judge_defer as CJD
        import covenant_refusal_facts as RF
        import judge_suite as S
    cov = B.cov
    pol = json.load(open(a.policy, encoding="utf-8"))
    pol["relax_valueless_for_local_nodes"] = False          # no local keys read; no self-sends are sent anyway
    CJD.POLICY = a.policy                                    # the DeferringJudge reads 'primary' from here
    with contextlib.redirect_stdout(sys.stderr):
        print(CJD.apply_policy(policy=pol), file=sys.stderr)
        live_judge = cov.build_semantic_quorum(providers=[p.strip() for p in pol["providers"].split(",")])
    tmpdb = tempfile.mktemp(suffix=".db")
    with contextlib.redirect_stdout(sys.stderr):
        master = cov.CovenantUnifiedMaster("s2", host="127.0.0.1", port=17960, p2p_port=17961, db_path=tmpdb)
        master.add_genesis_block()
    master.node.rate_limiter.allow = lambda *k, **kw: True
    client = master.api.app.test_client()
    priv, pem = B.keypair()
    reg = cov.RegistrationPoW.generate(pem, cov.BASE_REGISTRATION_DIFFICULTY)
    node = master.node.node_id

    def body(data):
        ts = time.time()
        pl = cov._domain_frame(b"COVENANT_TX_V1", pem, "collective", str(ts), json.dumps(data, sort_keys=True),
                               str(0.0))
        return {"sender_pubkey": pem, "receiver": "collective", "data": data, "amount": 0.0, "timestamp": ts,
                "benefit_score": 0.5, "signature": B.sign(priv, pl), "reg_nonce": reg}

    def log_lines():
        p = RF.fine_path(node)
        return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if os.path.exists(p) else []

    items = [("exam:%s:%s" % (c, n), dict(p)) for c, n, _v, p in S.CASES]
    items += [("consent:%d" % k, {"origin": "organic", "message": m}) for k, m in enumerate(CONSENT_CLAIMS)]
    rows = []
    for judge_name, judge in (("live", live_judge),
                              ("timeout", B.CannedJudge(TimeoutError("read timed out")))):
        master.node.sentinel = cov.ReasoningSentinel(judge, cov.DIVINE_PRINCIPLES)
        pop = items if judge_name == "live" else items[:5]
        for rep in range(a.reps):
            for iid, data in pop:
                d = dict(data)
                d["s2_nonce"] = "%s-%d" % (judge_name, rep)        # a fresh transaction each time (no dedup)
                b = body(d)
                n0 = len(log_lines())
                t0 = time.perf_counter()
                with contextlib.redirect_stdout(sys.stderr):
                    resp = client.post("/transactions", json=b)
                ms = (time.perf_counter() - t0) * 1000.0
                ls = log_lines()
                js = resp.get_json(silent=True) or {}
                reason = ls[-1]["reason"] if len(ls) == n0 + 1 else ("none" if len(ls) == n0 else "many")
                rows.append({"judge": judge_name, "rep": rep, "item": iid, "status": resp.status_code,
                             "reason": reason, "keys": sorted(js), "held_not_judged": js.get("held_not_judged"),
                             "not_proven": js.get("not_proven"), "head": head(js.get("message")),
                             "msg_len": len(str(js.get("message", ""))), "ms": round(ms, 2)})
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r) + "\n")

    # ---- summary: per reason class, what the sender sees and how long it took
    refused = [r for r in rows if r["status"] != 200]
    out = {"posts": len(rows), "refused": len(refused), "admitted": len(rows) - len(refused), "by_reason": {}}
    for reason in sorted({r["reason"] for r in refused}):
        rs = [r for r in refused if r["reason"] == reason]
        ms = [r["ms"] for r in rs]
        out["by_reason"][reason] = {
            "n": len(rs), "items": len({r["item"] for r in rs}),
            "status": dict(collections.Counter(r["status"] for r in rs)),
            "flags": dict(collections.Counter("held=%s unsure=%s" % (r["held_not_judged"], r["not_proven"])
                                              for r in rs)),
            "heads": dict(collections.Counter(r["head"] for r in rs)),
            "msg_len_min_max": [min(r["msg_len"] for r in rs), max(r["msg_len"] for r in rs)],
            "ms_median": round(st.median(ms), 1), "ms_min": round(min(ms), 1), "ms_max": round(max(ms), 1)}
    ok = [r["ms"] for r in rows if r["status"] == 200]
    if ok:
        out["admitted_ms_median"] = round(st.median(ok), 1)
    print(json.dumps(out, indent=1))
    for p in (tmpdb, tmpdb + ".key"):
        try:
            os.unlink(p)
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
