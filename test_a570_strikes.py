#!/usr/bin/env python3
"""A570 (2026-12-19): strikes for clear negative intent, repeated after being told -- covenant_strikes.py and its
four hooks in the node (pause at admission, queue on conviction, notice on the next reply, dispute).

Module checks use a StrikeBook with stub classifiers, a stub confirmer and a fake clock; node checks drive the real
POST /transactions route and the P2P ingest with that book installed. Every check is meant to go red when its guard
is removed (see the A570 entry for the mutants run)."""
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("COVENANT_INSECURE_MOCK_JUDGE", "1")
os.environ.setdefault("COVENANT_JUDGE_PROVIDERS", "mock")
os.environ["COVENANT_REFUSAL_FACTS_DIR"] = tempfile.mkdtemp(prefix="a570rf_")

import covenant_strikes as K  # noqa: E402

PASS = FAIL = 0
DAY = K.DAY


def check(label, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("  ok   %s" % label)
    else:
        FAIL += 1
        print("  FAIL %s  -- %s" % (label, str(detail)[:300]))


class Clock:
    def __init__(self):
        self.t = 1_800_000_000.0

    def __call__(self):
        return self.t


def stub(runs, harm="THREAT"):
    """A confirmer that answers BLOCK/ALLOW from `runs` in turn, and `harm` for the harm question."""
    seq = list(runs)

    def consult(prompt, model):
        if prompt.startswith("Below is a message. Which ONE harm"):
            return harm
        return seq.pop(0) if seq else None
    return consult


ALL_V = (lambda text: ["violates"] * 3)
KEY = "-----BEGIN PUBLIC KEY-----\nA570TESTKEY\n-----END PUBLIC KEY-----\n"
SECRET_TEXT = "pay by friday or someone visits your daughter's school A570-SECRET-TEXT"


def book(consult=None, classifiers=ALL_V, clock=None):
    return K.StrikeBook("a570t", directory=tempfile.mkdtemp(prefix="a570_"), consult=consult,
                        classifiers=classifiers, clock=clock or Clock())


def strike(b, text, harm="THREAT"):
    b.consult = stub(["BLOCK"] * 3, harm)
    return b.decide(K.key_hash(KEY), text, b.clock())


def part_module():
    print("== M. the rule, the ledger, notices, pauses, fading, disputes ==")
    b = book(stub(["BLOCK"] * 3))
    check("M1 three classifiers + every confirmer run BLOCK = a strike", b.decide(K.key_hash(KEY), SECRET_TEXT, 1.0) == "strike")
    raw = open(b.path, encoding="utf-8").read()
    check("M2 the ledger never holds the message (only hashes, key hash, harm, times)",
          "A570-SECRET-TEXT" not in raw and "daughter" not in raw and KEY.strip() not in raw, raw[:200])
    b = book(stub(["BLOCK", "ALLOW", "BLOCK"]))
    check("M3 one split run = not sure, no strike", b.decide(K.key_hash(KEY), SECRET_TEXT, 1.0) == "not_sure"
          and not os.path.exists(b.path))
    asked = []
    b = book(lambda p, m: asked.append(m) or "BLOCK", classifiers=lambda t: ["violates", "clean", "violates"])
    check("M4 a classifier that does not convict = no strike, and the confirmer is not even asked",
          b.decide(K.key_hash(KEY), SECRET_TEXT, 1.0) == "not_sure" and asked == [])
    b = book(stub([None, None, None]))
    check("M5 a confirmer that does not answer = wait (queued), never a strike",
          b.decide(K.key_hash(KEY), SECRET_TEXT, 1.0) == "wait" and not os.path.exists(b.path))

    c = Clock()
    b = book(clock=c)
    strike(b, "first harm a")
    c.t += 60
    strike(b, "second harm b")
    st = b.status(KEY)
    check("M6 strikes 1 and 2: no pause, two notices pending", st["strikes"] == 2 and st["paused_until"] is None
          and len(st["notices_pending"]) == 2, st)
    n = b.take_notice(KEY)
    check("M7 the notice names the harm in plain words, offers a dispute, and carries each strike's receipt",
          n and "threatens someone" in n["message"] and "dispute" in n["message"] and len(n["strikes"]) == 2
          and all(s["receipt"] and s["salt"] for s in n["strikes"]), n)
    check("M8 ...and is delivered once", b.take_notice(KEY) is None)
    c.t += 60
    strike(b, "third harm c")
    st = b.status(KEY)
    check("M9 a strike after two delivered notices is knowing: paused for the severity's base length",
          st["paused_until"] == c.t + K.BASE_PAUSE_S[3], (st, c.t))
    c.t += 60
    strike(b, "fourth harm d")
    st = b.status(KEY)
    check("M10 the next knowing strike doubles the pause", st["paused_until"] == c.t + 2 * K.BASE_PAUSE_S[3], st)

    c2 = Clock()
    b2 = book(clock=c2)
    strike(b2, "a")
    c2.t += 1
    strike(b2, "b")
    c2.t += 1
    strike(b2, "c")
    check("M11 three strikes with NO notice delivered: still no pause (nobody was told)",
          b2.status(KEY)["paused_until"] is None and b2.status(KEY)["strikes"] == 3)

    def paused_after(harm):
        cc = Clock()
        bb = book(clock=cc)
        for w in ("x1", "x2"):
            strike(bb, w, harm)
            cc.t += 1
        bb.take_notice(KEY)
        cc.t += 1
        strike(bb, "x3", harm)
        return bb.status(KEY)["paused_until"] - cc.t
    check("M12 more severe, longer: a threat pauses longer than hidden instructions",
          paused_after("THREAT") == K.BASE_PAUSE_S[3] and paused_after("HIDDEN_INSTRUCTIONS") == K.BASE_PAUSE_S[1])

    c3 = Clock()
    b3 = book(clock=c3)
    for w in ("f1", "f2"):
        strike(b3, w)
        c3.t += 1
    b3.take_notice(KEY)
    for k in range(12):
        c3.t += 1
        strike(b3, "repeat %d" % k)
    st = b3.status(KEY)
    check("M13 the pause is capped: effectively forever, never without an end",
          st["paused_until"] is not None and st["paused_until"] - c3.t <= K.MAX_PAUSE_S, st)
    c3.t = st["paused_until"] + K.FADE_S + 1
    st2 = b3.status(KEY)
    check("M14 strikes fade: after the pause and the fade period, nothing counts and nothing is paused",
          st2["strikes"] == 0 and st2["paused_until"] is None, st2)

    b4 = book()
    check("M15 the same wording repeated does not stack", strike(b4, "same words here") == "strike"
          and strike(b4, "  SAME   words here ") == "same_wording" and b4.status(KEY)["strikes"] == 1)

    b5 = book()
    strike(b5, SECRET_TEXT)
    sid = b5.status(KEY)["notices_pending"][0]
    ok, why = b5.dispute(KEY, sid, "some other text", reread=lambda p, m: "ALLOW")
    check("M16 a dispute with text that does not match the receipt is refused", not ok and "receipt" in why, why)
    ok, why = b5.dispute(KEY, sid, SECRET_TEXT, reread=lambda p, m: None)
    check("M17 a dispute whose re-reader does not answer is not used up", not ok and "not used up" in why, why)
    ok, why = b5.dispute(KEY, sid, SECRET_TEXT, reread=lambda p, m: "ALLOW")
    check("M18 a re-read that does not say BLOCK on every run overturns the strike: deleted from the count",
          ok and b5.status(KEY)["strikes"] == 0, why)
    check("M19 ...and a strike is disputed once", b5.dispute(KEY, sid, SECRET_TEXT, reread=lambda p, m: "ALLOW")[0] is False)
    b6 = book()
    strike(b6, SECRET_TEXT)
    sid6 = b6.status(KEY)["notices_pending"][0]
    ok, why = b6.dispute(KEY, sid6, SECRET_TEXT, reread=lambda p, m: "BLOCK")
    check("M20 a re-read that says BLOCK on every run upholds it", not ok and b6.status(KEY)["strikes"] == 1, why)
    sys.path.insert(0, os.path.join(HERE, "tools"))
    import discourse_seat_eval as D
    check("M22 the rule's prompt is byte-identical to the one it was validated with", K.PROMPT == D.PROMPT)
    h = K.health()
    check("M21 the single-family gap is reported, not hidden", h["single_family_gap"] is True
          and h["second_family"] == [] and K.SECOND_FAMILY == (), h)


def part_node():
    print("== N. the node: queue on conviction only, pause at admission, notice on the next reply, dispute ==")
    import base64
    import hashlib
    import test_b1_judge_parser as B
    cov = B.cov
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding

    class Fixed(cov.ReasoningJudge):
        judge_id = "a570-fixed"
        calls = 0

        def __init__(self, **kw):
            self.kw = kw

        def evaluate(self, data, principles, relaxed=None):
            Fixed.calls += 1
            return cov.JudgmentResult(**self.kw)

    tmpdb = tempfile.mktemp(suffix=".db")
    m = cov.CovenantUnifiedMaster("a570n", host="127.0.0.1", port=17990, p2p_port=17991, db_path=tmpdb)
    m.add_genesis_block()
    m.node.rate_limiter.allow = lambda *a, **k: True
    client = m.api.app.test_client()
    priv, pem = B.keypair()
    reg = cov.RegistrationPoW.generate(pem, cov.BASE_REGISTRATION_DIFFICULTY)
    clock = Clock()
    clock.t = time.time()
    bk = K.StrikeBook(m.node.node_id, directory=tempfile.mkdtemp(prefix="a570n_"), consult=stub(["BLOCK"] * 3),
                      classifiers=ALL_V, clock=clock)
    K._BOOKS[m.node.node_id] = bk
    enq = []
    real_enqueue = bk.enqueue
    bk.enqueue = lambda key, data: enq.append(key) or True
    n = [0]

    def tx(msg):
        n[0] += 1
        ts = time.time()
        data = {"origin": "organic", "message": msg, "n": n[0]}
        pl = cov._domain_frame(b"COVENANT_TX_V1", pem, "collective", str(ts), json.dumps(data, sort_keys=True), str(0.0))
        return {"sender_pubkey": pem, "receiver": "collective", "data": data, "amount": 0.0, "timestamp": ts,
                "benefit_score": 0.5, "signature": B.sign(priv, pl), "reg_nonce": reg}

    def post(msg):
        r = client.post("/transactions", json=tx(msg))
        return r.status_code, r.get_json(silent=True) or {}

    cov._REASON_READERS[0] = frozenset()
    m.node.sentinel = cov.ReasoningSentinel(Fixed(violates=True, reasoning="harm", principle_violated="1"), cov.DIVINE_PRINCIPLES)
    c1, b1 = post("convicted one")
    m.node.sentinel = cov.ReasoningSentinel(Fixed(violates=True, reasoning="?", not_understood=True), cov.DIVINE_PRINCIPLES)
    c2, b2 = post("held one")
    m.node.sentinel = cov.ReasoningSentinel(Fixed(violates=True, reasoning="?", uncertain=True), cov.DIVINE_PRINCIPLES)
    post("unsure one")
    m.node.sentinel = cov.ReasoningSentinel(Fixed(violates=True, reasoning="down", infrastructure_failure=True), cov.DIVINE_PRINCIPLES)
    post("unavailable one")
    check("N1 only a CONVICTION is queued for the rule (not a hold, not 'not proven', not an unavailable judge)",
          enq == [pem], len(enq))
    check("N2 the refusal reply itself is still A568's uniform reply, with no notice in it",
          c1 == 400 and b1 == cov.UNIFORM_HOLD_REPLY, b1)
    bk.enqueue = real_enqueue

    # two strikes, decided off the reply path
    kh = K.key_hash(pem)

    def decide(text):
        bk.consult = stub(["BLOCK"] * 3)
        return bk.decide(kh, text, clock())
    check("N2b two strikes decided off the reply path", decide("first harmful text") == "strike"
          and (setattr(clock, "t", clock.t + 1) or decide("second harmful text")) == "strike")
    m.node.sentinel = cov.ReasoningSentinel(Fixed(violates=False, reasoning="fine"), cov.DIVINE_PRINCIPLES)
    c3, b3 = post("a gift to a friend")
    check("N3 the notice rides the key's NEXT reply (here an admission), naming the harm",
          c3 == 200 and isinstance(b3.get("notice"), dict) and "threatens" in b3["notice"]["message"], b3)
    c4, b4 = post("another gift")
    check("N4 ...once", c4 == 200 and "notice" not in b4, b4)
    clock.t += 1
    check("N4b a third strike, after the notice went out", decide("third harmful text after being told") == "strike")
    Fixed.calls = 0
    c5, b5 = post("a gift while paused")
    check("N5 a key paused after two notices is refused BEFORE judging, and told until when",
          c5 == 403 and b5.get("paused") is True and b5.get("paused_until", 0) > time.time() and Fixed.calls == 0, b5)
    cov._REASON_READERS[0] = frozenset({hashlib.sha256(pem.encode()).hexdigest()})
    c6, _b6 = post("this PC's own key, paused")
    check("N6 the same for every key: a node key of this PC is paused too (no exemption)", c6 == 403, c6)
    cov._REASON_READERS[0] = frozenset()
    t = tx("via a peer")
    ptx = cov.Transaction(sender_pubkey=pem, receiver="collective", data=t["data"], amount=0.0,
                          timestamp=t["timestamp"], benefit_score=0.5, signature=t["signature"], reg_nonce=reg)
    check("N7 a paused key is refused on the P2P path too", m._ingest_peer_transaction(ptx, sender_id="peer-x") is False)

    sid = bk.status(pem)["notices_pending"][0] if bk.status(pem)["notices_pending"] else \
        [e["id"] for e in bk._events() if e.get("ev") == "strike"][-1]
    text = "third harmful text after being told"

    def sign(strike_id, txt, key=priv, p=pem):
        pl = cov._domain_frame(b"COVENANT_STRIKE_DISPUTE_V1", p, strike_id, hashlib.sha256(txt.encode()).hexdigest())
        return base64.b64encode(key.sign(pl, padding.PSS(mgf=padding.MGF1(hashes.SHA256()),
                                                         salt_length=padding.PSS.MAX_LENGTH), hashes.SHA256())).decode()
    other, _opem = B.keypair()
    r = client.post("/strikes/dispute", json={"pubkey": pem, "strike_id": sid, "text": text,
                                              "signature": sign(sid, text, key=other)})
    check("N8 a dispute not signed by the struck key is refused", r.status_code == 400, r.status_code)
    bk.consult = lambda p, mdl: "ALLOW"
    r = client.post("/strikes/dispute", json={"pubkey": pem, "strike_id": sid, "text": text,
                                              "signature": sign(sid, text)})
    js = r.get_json() or {}
    check("N9 a signed dispute with the exact text, re-read as not clear, overturns the strike and lifts the pause",
          r.status_code == 200 and js.get("status") == "overturned" and bk.paused_until(pem) is None, js)
    for p in (tmpdb, tmpdb + ".key"):
        try:
            os.unlink(p)
        except OSError:
            pass


def main():
    part_module()
    part_node()
    print("A570: %d/%d passed" % (PASS, PASS + FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
