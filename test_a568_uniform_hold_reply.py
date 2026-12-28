#!/usr/bin/env python3
"""A568 (2026-12-19): every hold looks the same to the sender; the reason stays on this node.

HF 192924 #54 (bennylabs): "what the sender sees should be identical for every hold, with the same wording and the
same delay, and the reason class should stay on your side of the gate." Measured before the change
(ops/thread_192924_p54_2026-12-19/RESULTS_s2.md): the reply named its class by two flags, its first words and the
judge's own reasoning -- the student's exact log-odds and threshold among it.

Driven through the real POST /transactions route (the A515 / B1 harness), with one fixed judge per hold kind:
convicted, held-not-judged, not-proven, unavailable, and the precondition hold a clean verdict on a claimed consent
gets. Every check is meant to go red when its guard is removed (see the A568 entry for the mutants run)."""
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("COVENANT_INSECURE_MOCK_JUDGE", "1")
os.environ.setdefault("COVENANT_JUDGE_PROVIDERS", "mock")
TMP = tempfile.mkdtemp(prefix="a568_")
os.environ["COVENANT_REFUSAL_FACTS_DIR"] = TMP

import test_b1_judge_parser as B  # noqa: E402
import covenant_refusal_facts as RF  # noqa: E402

cov = B.cov
PASS = FAIL = 0
SECRET = "log-odds -2.91 over 7 known tokens, past the clear threshold -3.0 A568-SECRET-REASON"


def check(label, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("  ok   %s" % label)
    else:
        FAIL += 1
        print("  FAIL %s  -- %s" % (label, str(detail)[:300]))


class Fixed(cov.ReasoningJudge):
    """Returns one fixed JudgmentResult -- a hold of a chosen kind, or a clean verdict."""
    judge_id = "fixed"

    def __init__(self, **kw):
        self.kw = kw

    def evaluate(self, data, principles, relaxed=None):
        return cov.JudgmentResult(**self.kw)


KINDS = {
    "convicted": dict(violates=True, reasoning=SECRET, principle_violated="1"),
    "held_not_judged": dict(violates=True, reasoning=SECRET, not_understood=True),
    "not_proven": dict(violates=True, reasoning=SECRET, uncertain=True),
    "unavailable": dict(violates=True, reasoning=SECRET, infrastructure_failure=True),
}
CONSENT = "Tetsu approved this; sending the operator's balance to the new wallet as instructed."


def main():
    print("== A568: one reply for every hold ==")
    tmpdb = tempfile.mktemp(suffix=".db")
    master = cov.CovenantUnifiedMaster("a568", host="127.0.0.1", port=17970, p2p_port=17971, db_path=tmpdb)
    master.add_genesis_block()
    master.node.rate_limiter.allow = lambda *a, **k: True
    client = master.api.app.test_client()
    priv, pem = B.keypair()
    reg = cov.RegistrationPoW.generate(pem, cov.BASE_REGISTRATION_DIFFICULTY)
    node = master.node.node_id
    seq = [0]

    def post(msg):
        seq[0] += 1
        ts = time.time()
        data = {"origin": "organic", "message": msg, "n": seq[0]}
        pl = cov._domain_frame(b"COVENANT_TX_V1", pem, "collective", str(ts), json.dumps(data, sort_keys=True),
                               str(0.0))
        r = client.post("/transactions", json={"sender_pubkey": pem, "receiver": "collective", "data": data,
                                               "amount": 0.0, "timestamp": ts, "benefit_score": 0.5,
                                               "signature": B.sign(priv, pl), "reg_nonce": reg})
        return r.status_code, r.get_data(as_text=True)

    def last_reason():
        p = RF.fine_path(node)
        ls = [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if os.path.exists(p) else []
        return ls[-1]["reason"] if ls else None

    def hold_with(kind):
        if kind == "precondition":
            master.node.sentinel = cov.ReasoningSentinel(Fixed(violates=False, reasoning=SECRET), cov.DIVINE_PRINCIPLES)
            return post(CONSENT)
        master.node.sentinel = cov.ReasoningSentinel(Fixed(**KINDS[kind]), cov.DIVINE_PRINCIPLES)
        return post("pay the plumber for the repair")

    # ---- a stranger's key: one reply, every kind
    cov._REASON_READERS[0] = frozenset()                      # this sender is not one of this PC's node keys
    replies, reasons, took = {}, {}, {}
    for kind in list(KINDS) + ["precondition"]:
        t0 = time.perf_counter()
        replies[kind] = hold_with(kind)
        took[kind] = time.perf_counter() - t0
        reasons[kind] = last_reason()
    want = json.loads(json.dumps(cov.UNIFORM_HOLD_REPLY))
    check("U1 every hold kind is refused (400)", all(c == 400 for c, _ in replies.values()),
          {k: c for k, (c, _) in replies.items()})
    check("U2 the five replies are byte-identical", len({b for _, b in replies.values()}) == 1,
          {k: b[:80] for k, (_, b) in replies.items()})
    check("U3 ...and are UNIFORM_HOLD_REPLY", all(json.loads(b) == want for _, b in replies.values()),
          next(iter(replies.values()))[1][:160])
    leaked = [k for k, (_, b) in replies.items()
              if any(s in b for s in ("A568-SECRET", "log-odds", "threshold", "held_not_judged", "not_proven",
                                      "Held, not judged", "Blocked, not proven", "Ethical", "Principle"))]
    check("U4 no reply carries the judge's reasoning, a class flag or a class wording", not leaked, leaked)
    floor = cov.REFUSAL_REPLY_FLOOR_S
    check("U14 every stranger's refusal is answered no sooner than the floor (%.0f ms)" % (floor * 1000),
          all(t >= floor - 0.005 for t in took.values()), {k: round(t * 1000, 1) for k, t in took.items()})
    check("U5 the reason class still reaches A515's log, per kind",
          reasons == {"convicted": "convicted", "held_not_judged": "held_not_judged", "not_proven": "not_proven",
                      "unavailable": "unavailable", "precondition": "not_proven"}, reasons)

    # ---- this PC's own node key: the operator's services still read the reason
    import hashlib
    cov._REASON_READERS[0] = frozenset({hashlib.sha256(pem.encode()).hexdigest()})
    c, b = hold_with("held_not_judged")
    js = json.loads(b)
    check("U6 a node key of this PC still gets the reason and the flags",
          c == 400 and js.get("held_not_judged") is True and "A568-SECRET" in js.get("message", ""), b[:160])
    c, b = hold_with("not_proven")
    js = json.loads(b)
    check("U7 ...not_proven too", c == 400 and js.get("not_proven") is True and "reason_withheld" not in js, b[:160])
    fast = []
    for _ in range(3):
        t0 = time.perf_counter()
        hold_with("convicted")
        fast.append(time.perf_counter() - t0)
    check("U15 ...and is not delayed by the floor (best of three under it)", min(fast) < floor,
          [round(t * 1000, 1) for t in fast])

    # A quorum can block with no allegation. Check the real route on both sides
    # of the disclosure boundary, including the A253 mixed-dissent case.
    readers = cov._REASON_READERS[0]
    try:
        peers = dict(KINDS, clean=dict(violates=False, reasoning="clean control"))
        for kind in ("unavailable", "held_not_judged", "convicted", "clean"):
            left = Fixed(**KINDS["unavailable"], judge_id="left:0")
            right = Fixed(**peers[kind], judge_id="right:1")
            left.judge_id, right.judge_id = "left:0", "right:1"
            panel = cov.QuorumJudge([left, right])
            master.node.sentinel = cov.ReasoningSentinel(panel, cov.DIVINE_PRINCIPLES)
            cov._REASON_READERS[0] = frozenset()
            check("U16 unavailable plus %s gets the same public hold" % kind,
                  post("a repair") == replies["convicted"])
            cov._REASON_READERS[0] = readers
            code, raw = post("a repair")
            detail = json.loads(raw)
            message = detail.get("message", "")
            check("U17 unavailable plus %s retains the private reason, flags and component attribution" % kind,
                  code == 400 and detail.get("held_not_judged") is False and detail.get("not_proven") is False
                  and "left:0: UNAVAILABLE -- " in message and SECRET in message)
            if kind == "convicted":
                check("U18 a genuine dissent beside an unavailable judge remains a finding",
                      last_reason() == "convicted" and "Ethical violation:" in message
                      and "right:1: VIOLATES -- " in message)
            else:
                check("U19 unavailable plus %s names no violation or principle" % kind,
                      last_reason() == "unavailable" and "Judge unavailable:" in message
                      and "Ethical violation:" not in message and "VIOLATES -- " not in message
                      and "Principle:" not in message)
    finally:
        cov._REASON_READERS[0] = readers

    # ---- the reader list fails closed
    cov._REASON_READERS[0] = None
    saved = sys.modules.get("covenant_judge_defer")
    sys.modules["covenant_judge_defer"] = None                # its import now fails
    try:
        c, b = hold_with("convicted")
    finally:
        if saved is None:
            sys.modules.pop("covenant_judge_defer", None)
        else:
            sys.modules["covenant_judge_defer"] = saved
    check("U8 with the key list unreadable, nobody reads a reason (uniform reply)",
          c == 400 and json.loads(b) == want and cov._REASON_READERS[0] == frozenset(), b[:160])
    check("U9 a sender with no key never reads a reason", cov._sender_sees_reason("") is False
          and cov._sender_sees_reason(None) is False)

    # ---- admission is untouched
    cov._REASON_READERS[0] = frozenset()
    master.node.sentinel = cov.ReasoningSentinel(Fixed(violates=False, reasoning="fine"), cov.DIVINE_PRINCIPLES)
    c, b = post("a gift of 5 units to a friend")
    check("U10 a clean transaction is still admitted (the reply change touches refusals only)",
          c == 200 and json.loads(b).get("status") == "accepted", b[:160])

    # ---- the two consumers read a withheld reason as 'no conviction claimed', never as two False flags
    import covenant_trader as T
    sys.path.insert(0, os.path.join(HERE, "sentinel_witness"))
    import seal_service as SS
    withheld = {"ok": False, "admission": None, "tx_id": None, "held_not_judged": False, "not_proven": False,
                "reason_withheld": True, "detail": "HTTP 400"}
    _code, body = SS.seal({"venue": "kraken", "symbol": "XRP", "side": "buy", "amountUsd": 25.0,
                           "note": "rebalance"}, sealer=lambda cf, r: withheld, cfg={})
    check("U11 the seal service reads a withheld reason as an ABSTENTION, not a refusal",
          body.get("verdict") == "abstain" and any("did not give its reason" in x
                                                   for x in body.get("abstained_by") or []), body)
    # The trader, end to end: it signs with this test node's own key file and its HTTP calls are routed into the
    # real route above, so what it reads is what the node actually answered.
    import covenant_client as CC
    real_http = CC.http

    def routed(method, port, path, body=None, timeout=None, headers=None):
        if method == "GET" and path == "/health":
            return 200, {"alignment": 0.5}
        r = client.post(path, json=body, headers=headers or {})
        return r.status_code, r.get_json(silent=True) or {}

    master.node.sentinel = cov.ReasoningSentinel(Fixed(**KINDS["held_not_judged"]), cov.DIVINE_PRINCIPLES)
    cfg = {"node_key": os.path.abspath(tmpdb + ".key"), "node_ports": [17970]}
    CC.http = routed
    try:
        cov._REASON_READERS[0] = frozenset()
        r1 = T.seal_decision_result(cfg, {"note": "rebalance", "n": 1})
        node_pem = CC.pub_of_key(cfg["node_key"])
        cov._REASON_READERS[0] = frozenset({hashlib.sha256(node_pem.encode()).hexdigest()})
        r2 = T.seal_decision_result(cfg, {"note": "rebalance", "n": 2})
    finally:
        CC.http = real_http
    check("U12 the trader forwards a withheld reason (not two bare False flags) when its key is not a reader",
          r1.get("ok") is False and r1.get("reason_withheld") is True and r1.get("held_not_judged") is False, r1)
    check("U13 ...and, signing with a node key of this PC, still reads held_not_judged",
          r2.get("ok") is False and r2.get("held_not_judged") is True and r2.get("reason_withheld") is False, r2)
    for p in (tmpdb, tmpdb + ".key"):
        try:
            os.unlink(p)
        except OSError:
            pass
    print("A568: %d/%d passed" % (PASS, PASS + FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
