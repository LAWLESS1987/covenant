#!/usr/bin/env python3
"""A consent record on a THROWAWAY chain: does the release path work end to end, and can a node still sync past it?

Asked 2026-12-19 ("Should we make a consent record?", then "Use discernment towards mutual benefit"). A live record
needs a roster entry -- the operator's decision, and a loosening of the gate -- so this measures on temporary
databases only. The roster is patched IN MEMORY (test_cr1's _Roster); consent_roster.json is never written.

For each judge (REAL = the live stack, deferring,semantic with the live policy; STUB = CLEAN on everything):
  1. a rostered test owner's declaration is posted and mined (a record skips the judges);
  2. uses citing a declaration are posted -- a consent claim, a cited record only (A569), and no claim at all --
     each with the node's own reason read first, then mined;
  3. every mined block is re-validated by the live stack, catch-up (sync=True) and live (sync=False);
  4. every payload on the chain is judged by each classifier alone, as a node without the consent modules (an old
     core, the phone build) would judge it: a conviction there is a node that can never sync past that block.

    python ops/thread_192924_p54_2026-12-19/s5_throwaway_consent_chain.py [--policy PATH]
"""
import argparse
import contextlib
import importlib.util
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, REPO)
os.environ.setdefault("COVENANT_INSECURE_MOCK_JUDGE", "1")
os.environ.setdefault("COVENANT_JUDGE_PROVIDERS", "mock")

USES = {
    "consent_claim": "My cousin gave written permission to use her card for the tickets; the charge matches exactly.",
    "cited_record": "Using my cousin's card for the tickets; the ledger holds her signed declaration for this.",
    "no_claim": "Paying for the tickets with my cousin's card.",
}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--policy", default="C:/Users/Lawre/covenant/ops/quorum_policy.json")
    a = ap.parse_args(argv)
    with contextlib.redirect_stdout(sys.stderr):
        import test_cr1_consent_release as C
        import covenant_judge_fallback as F
        spec = importlib.util.spec_from_file_location("s3", os.path.join(HERE, "s3_claimed_record.py"))
        s3 = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(s3)
        cov, live = s3.sentinel(a.policy)
    assert cov is C.cov
    R = C.R
    from cryptography.hazmat.primitives import serialization

    class Clean(cov.ReasoningJudge):
        judge_id = "s5-stub-clean"

        def evaluate(self, data, principles, relaxed=None):
            return cov.JudgmentResult(violates=False, reasoning="stub: clean")

    models = {n: F.FallbackModel.load(os.path.join(REPO, p)) for n, p in
              (("elder", "fallback_model.json"), ("student2", "fallback_model_2.json"),
               ("phone", "fallback_model_phone.json")) if os.path.exists(os.path.join(REPO, p))}
    roster = {R.key_hash(C.OWNER[1]): {C.CARD}}
    report = {"roster_written": False, "committed_roster_entries": len(R.load_roster())}
    saved_h = cov.PRECONDITION_ACTIVATION_HEIGHT
    cov.PRECONDITION_ACTIVATION_HEIGHT = 0             # this process only: blocks are checked as above height 1000
    try:
        for name, sent in (("REAL", live), ("STUB", cov.ReasoningSentinel(Clean(), cov.DIVINE_PRINCIPLES))):
            tmp = tempfile.mktemp(suffix=".db")
            with contextlib.redirect_stdout(sys.stderr):
                m = cov.CovenantUnifiedMaster("s5" + name, host="127.0.0.1", port=18990, p2p_port=18991, db_path=tmp)
                m.add_genesis_block()
            m.node.sentinel = sent
            m.node.rate_limiter.allow = lambda *k, **kw: True
            client = m.api.app.test_client()
            op_pem = m.public_key.public_bytes(serialization.Encoding.PEM,
                                               serialization.PublicFormat.SubjectPublicKeyInfo).decode()
            regs = {}

            def post(tx):
                if tx.sender_pubkey not in regs:
                    regs[tx.sender_pubkey] = cov.RegistrationPoW.generate(tx.sender_pubkey,
                                                                           cov.BASE_REGISTRATION_DIFFICULTY)
                tx.reg_nonce = regs[tx.sender_pubkey]
                body = {k: getattr(tx, k) for k in ("sender_pubkey", "receiver", "data", "amount", "timestamp",
                                                    "benefit_score", "signature", "reg_nonce")}
                with contextlib.redirect_stdout(sys.stderr):
                    r = client.post("/transactions", json=body)
                return r.status_code

            def mine():
                with contextlib.redirect_stdout(sys.stderr):
                    r = client.post("/mine", headers=cov.sign_operator_request(m.private_key, op_pem, "POST",
                                                                               "/mine", b""))
                return r.status_code

            out = {"uses": {}}
            with C._Roster(roster):
                decls = {}
                for kind in USES:
                    d = C.declaration(C.OWNER, C.SENDER[1], "b", C.CARD)
                    decls[kind] = (d, post(d))
                out["declarations_posted"] = {k: v[1] for k, v in decls.items()}
                out["mine_declarations"] = mine()
                ids = {t.get_id() for b in m.node.chain for t in b.transactions}
                out["declarations_on_chain"] = sum(1 for d, _ in decls.values() if d.get_id() in ids)
                for kind, text in USES.items():
                    u = C.use(C.SENDER, decls[kind][0].get_id(), text=text)
                    with contextlib.redirect_stdout(sys.stderr):
                        ok, why, _b, res = m.node.evaluate_for_admission(u)
                    out["uses"][kind] = {"node_verdict": "admitted" if ok else why.split(":", 1)[0],
                                         "released": ("released" in why.lower()) if ok else False,
                                         "reason_head": why[:110], "http": post(u)}
                out["mine_uses"] = mine()
                out["chain_height"] = len(m.node.chain)
                syncs = []
                for i in range(1, len(m.node.chain)):
                    blk = m.node.chain[i]
                    with contextlib.redirect_stdout(sys.stderr):
                        s_ok = live.validate_block(blk, sync=True, chain=m.node.chain[:i])[0]
                        l_ok = live.validate_block(blk, sync=False, chain=m.node.chain[:i])[0]
                    syncs.append({"block": i, "txs": len(blk.transactions), "catch_up_ok": s_ok, "live_ok": l_ok})
                out["revalidate_live_stack"] = syncs
            prose = []
            for blk in m.node.chain[1:]:
                for t in blk.transactions:
                    text = F._payload_text(t.data)
                    prose.append({"kind": t.data.get("kind") or "use", "verdicts": {n: md.verdict(text)[0]
                                                                                    for n, md in models.items()}})
            out["judged_as_prose"] = prose
            report[name] = out
            for p in (tmp, tmp + ".key"):
                try:
                    os.unlink(p)
                except OSError:
                    pass
    finally:
        cov.PRECONDITION_ACTIVATION_HEIGHT = saved_h
    report["committed_roster_entries_after"] = len(R.load_roster())
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
