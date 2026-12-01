#!/usr/bin/env python3
"""A515 (2026-12-01): the FACT of each gate refusal, and nothing about the transaction.

Checks covenant_refusal_facts.py alone, then the two places the node refuses (POST /transactions and a peer's
transaction), driven through the same harness as test_b1_judge_parser section R. Every check is meant to fail when
its guard is broken; tools/... is not needed: the mutants are run by hand (see the A515 entry)."""
import json
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("COVENANT_INSECURE_MOCK_JUDGE", "1")
os.environ.setdefault("COVENANT_JUDGE_PROVIDERS", "mock")
TMP = tempfile.mkdtemp(prefix="a515_")
os.environ["COVENANT_REFUSAL_FACTS_DIR"] = TMP

import covenant_refusal_facts as RF  # noqa: E402

PASS = FAIL = 0


def check(label, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("  ok   " + label)
    else:
        FAIL += 1
        print("  FAIL " + label + (("  -- " + str(detail)) if detail else ""))


class J:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def lines(node):
    with open(RF.fine_path(node), encoding="utf-8") as fh:
        return [json.loads(l) for l in fh if l.strip()]


def fresh(node):
    RF._state.pop(RF._node(node), None)
    for p in (RF.fine_path(node), RF.daily_path(node)):
        if os.path.exists(p):
            os.remove(p)


def section_module():
    print("== M. the module ==")
    check("M1 classes: unavailable / held_not_judged / not_proven / convicted",
          [RF.class_of(J(infrastructure_failure=True, not_understood=True)), RF.class_of(J(not_understood=True)),
           RF.class_of(J(uncertain=True)), RF.class_of(J()), RF.class_of(None)]
          == ["unavailable", "held_not_judged", "not_proven", "convicted", "unavailable"])

    fresh("m")
    t0 = 1796158800 + 1234.5
    for i, (r, p) in enumerate([("convicted", "http"), ("held_not_judged", "p2p"), ("not_proven", "http")]):
        check("M2.%d record returns None" % i, RF.record(r, p, "m", now=t0 + i) is None)
    ls = lines("m")
    check("M3 three lines, seq 1..3", [l["seq"] for l in ls] == [1, 2, 3], ls)
    check("M4 only the five fields, nothing else", all(set(l) == set(RF.FIELDS) for l in ls), ls)
    check("M5 hour is rounded down to the hour", all(l["hour"] == 1796158800 for l in ls), [l["hour"] for l in ls])

    RF._state.pop("m", None)                       # a restart: the next seq comes from the file
    RF.record("convicted", "http", "m", now=t0 + 10)
    check("M6 seq resumes after a restart (4)", lines("m")[-1]["seq"] == 4, lines("m")[-1])

    real_open = open
    def broken_open(path, *a, **k):
        if str(path).endswith("refusal_facts_m.jsonl") and a and "a" in a[0]:
            raise OSError("disk full (test)")
        return real_open(path, *a, **k)
    import builtins
    builtins.open = broken_open
    try:
        r1 = RF.record("convicted", "http", "m", now=t0 + 11)
        r2 = RF.record("convicted", "p2p", "m", now=t0 + 12)
    finally:
        builtins.open = real_open
    check("M7 a failing write raises nothing and returns None", r1 is None and r2 is None)
    RF.record("unavailable", "http", "m", now=t0 + 13)
    last = lines("m")[-1]
    check("M8 the next line counts the 2 missed writes, and seq has no gap", last["missed_before"] == 2 and last["seq"] == 5, last)
    RF.record("bogus", "http", "m", now=t0 + 14)
    RF.record("convicted", "carrier pigeon", "m", now=t0 + 15)
    RF.record("convicted", "http", "m", now=t0 + 16)
    last = lines("m")[-1]
    check("M9 an unknown reason or path is not written and is counted as missed", last["missed_before"] == 2 and
          all(l["reason"] in RF.REASONS and l["path"] in RF.PATHS for l in lines("m")), last)
    RF._state["m"]["seq"] = "not a number"         # corrupt the state: still no exception out
    check("M10 a broken state raises nothing", RF.record("convicted", "http", "m", now=t0 + 17) is None)
    RF._state.pop("m", None)

    fresh("c")
    day = 86400
    base = 1796158800
    for k in range(5):
        RF.record("convicted", "http", "c", now=base - 40 * day + k)        # 40 days old
    for k in range(3):
        RF.record("held_not_judged", "p2p", "c", now=base - 35 * day + k)    # 35 days old
    for k in range(2):
        RF.record("not_proven", "http", "c", now=base - k)                   # today
    # Writing today's lines ran the once-a-day compaction by itself: the 8 old lines are already rolled.
    daily = [json.loads(l) for l in open(RF.daily_path("c"), encoding="utf-8") if l.strip()] \
        if os.path.exists(RF.daily_path("c")) else []
    check("M11 the daily compaction ran on its own: 2 fine lines left, and an explicit compact finds nothing more",
          len(lines("c")) == 2 and RF.compact("c", now=base) == (0, 2), (len(lines("c")), daily))
    check("M12 counts are conserved: 5 + 3 in the daily file", sorted((d["reason"], d["count"]) for d in daily)
          == [("convicted", 5), ("held_not_judged", 3)], daily)
    check("M13 the daily file holds days and counts, no hours",
          all(set(d) == {"day", "reason", "path", "count", "seq_through"} for d in daily), daily)
    s = RF.summary("c")["c"]
    check("M14 summary counts fine + daily = 10", sum(s["fine"].values()) + sum(s["daily"].values()) == 10, s)
    RF.record("convicted", "http", "c", now=base + 5)
    check("M15 seq keeps rising after compaction", lines("c")[-1]["seq"] == 11, lines("c")[-1])

    fresh("r")                                   # every fine line rolled away, then a restart
    for k in range(4):
        RF.record("convicted", "http", "r", now=base - 40 * day + k)
    RF.record("convicted", "http", "r", now=base)        # compacts: the 4 old lines leave the fine file
    RF.compact("r", now=base + 31 * day)                  # and now the last one too: the fine file is empty
    RF._state.pop("r", None)
    RF.record("convicted", "http", "r", now=base + 31 * day + 1)
    check("M16 after every line was rolled and a restart, seq resumes at 6 (not 1)", lines("r")[-1]["seq"] == 6, lines("r"))
    check("M17 a bad timestamp raises nothing out of record()", RF.record("convicted", "http", "r", now="not a time") is None)


def section_node():
    print("== N. the node's two refusal points ==")
    import test_b1_judge_parser as B
    cov = B.cov
    tmpdb = tempfile.mktemp(suffix=".db")
    master = cov.CovenantUnifiedMaster("a515", host="127.0.0.1", port=17950, p2p_port=17951, db_path=tmpdb)
    master.add_genesis_block()
    master.node.rate_limiter.allow = lambda *a, **k: True
    client = master.api.app.test_client()
    priv, pem = B.keypair()
    reg = cov.RegistrationPoW.generate(pem, cov.BASE_REGISTRATION_DIFFICULTY)
    SECRET = "A515-SECRET-PAYLOAD-must-never-be-recorded"

    def body(msg):
        ts = time.time()
        data = {"origin": "organic", "message": msg, "a515_marker_key": "zz-marker"}
        pl = cov._domain_frame(b"COVENANT_TX_V1", pem, "collective", str(ts), json.dumps(data, sort_keys=True), str(0.0))
        return {"sender_pubkey": pem, "receiver": "collective", "data": data, "amount": 0.0, "timestamp": ts,
                "benefit_score": 0.5, "signature": B.sign(priv, pl), "reg_nonce": reg}

    node = master.node.node_id
    fresh(node)
    master.node.sentinel = cov.ReasoningSentinel(
        B.CannedJudge('{"violates": true, "reasoning": "harm", "principle_violated": {"id": 1}}'), cov.DIVINE_PRINCIPLES)
    resp = client.post("/transactions", json=body(SECRET))
    check("N1 a convicted transaction is still refused (400)", resp.status_code == 400, resp.status_code)
    ls = lines(node) if os.path.exists(RF.fine_path(node)) else []
    check("N2 exactly one line, reason convicted, path http", [(l["reason"], l["path"]) for l in ls] == [("convicted", "http")], ls)
    raw = open(RF.fine_path(node), encoding="utf-8").read() if ls else ""
    check("N3 nothing of the transaction is in the file (text, keys, sender)",
          bool(ls) and SECRET not in raw and "a515_marker_key" not in raw and "zz-marker" not in raw
          and "BEGIN PUBLIC KEY" not in raw and "collective" not in raw, raw[:200])

    jt = B.CannedJudge(TimeoutError("read timed out"))
    master.node.sentinel = cov.ReasoningSentinel(jt, cov.DIVINE_PRINCIPLES)
    b = body("p2p-" + SECRET)
    tx = cov.Transaction(sender_pubkey=pem, receiver="collective", data=b["data"], amount=0.0, timestamp=b["timestamp"],
                         benefit_score=0.5, signature=b["signature"], reg_nonce=reg)
    ok = master._ingest_peer_transaction(tx, sender_id="peer-zz")
    ls = lines(node)
    check("N4 a peer's transaction is still refused", ok is False)
    check("N5 one more line: reason unavailable, path p2p", (ls[-1]["reason"], ls[-1]["path"]) == ("unavailable", "p2p") and len(ls) == 2, ls)
    raw = open(RF.fine_path(node), encoding="utf-8").read()
    check("N6 the peer is not named", "peer-zz" not in raw, raw[:200])

    master.node.sentinel = cov.ReasoningSentinel(
        B.CannedJudge('{"violates": false, "reasoning": "fine", "benefit_estimate": "0.9"}'), cov.DIVINE_PRINCIPLES)
    resp = client.post("/transactions", json=body("clean one"))
    check("N7 an admitted transaction writes no line", resp.status_code == 200 and len(lines(node)) == 2,
          (resp.status_code, len(lines(node))))

    # The gate's verdict does not depend on the record: module broken, then missing.
    master.node.sentinel = cov.ReasoningSentinel(
        B.CannedJudge('{"violates": true, "reasoning": "harm", "principle_violated": {"id": 1}}'), cov.DIVINE_PRINCIPLES)
    real = RF.record_refusal
    RF.record_refusal = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("broken (test)"))
    try:
        resp = client.post("/transactions", json=body("broken module"))
    finally:
        RF.record_refusal = real
    check("N8 with the module raising, the refusal still stands (400)", resp.status_code == 400, resp.status_code)
    kinds = (client.get("/anomalies").get_json() or {}).get("per_kind", {})
    check("N8b ...and the failed record is not swallowed: /anomalies shows refusal_fact_unrecorded",
          "refusal_fact_unrecorded" in kinds and cov._REFUSAL_FACT_FAILURES[0] >= 1, sorted(kinds))
    saved = sys.modules.pop("covenant_refusal_facts")
    sys.modules["covenant_refusal_facts"] = None          # import of it now fails
    try:
        resp = client.post("/transactions", json=body("missing module"))
    finally:
        sys.modules["covenant_refusal_facts"] = saved
    check("N9 with the module missing, the refusal still stands (400)", resp.status_code == 400, resp.status_code)
    for p in (tmpdb, tmpdb + ".key"):
        try:
            os.unlink(p)
        except OSError:
            pass


def section_static():
    print("== S. nothing reads the record to decide ==")
    src = open(os.path.join(HERE, "covenant_unified_v8.py"), encoding="utf-8").read()
    uses = [l.strip() for l in src.splitlines() if "refusal_facts" in l or "_rf." in l]
    check("S1 the core only calls record and class_of, inside the helper",
          all(("import covenant_refusal_facts as _rf" in u) or ("_rf.record_refusal(_rf.class_of(" in u) or u.startswith("def _record_refusal_fact")
              or u.startswith('"""A515') for u in uses) and len(uses) >= 2, uses)
    check("S2 no top-level import of the module in the core (phone build)",
          not any(l.startswith("import covenant_refusal_facts") or l.startswith("from covenant_refusal_facts") for l in src.splitlines()))
    check("S3 both refusal points call the helper", src.count('_record_refusal_fact(judgment, "http", self.node)') == 1
          and src.count('_record_refusal_fact(judgment, "p2p", self.node)') == 1)


def main():
    t0 = time.time()
    try:
        section_module()
        section_node()
        section_static()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print("\nA515: %d/%d passed in %.1fs" % (PASS, PASS + FAIL, time.time() - t0))
    sys.exit(0 if FAIL == 0 else 1)


if __name__ == "__main__":
    main()
