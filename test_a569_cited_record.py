#!/usr/bin/env python3
"""A569 (2026-12-19): a record about someone else's value, cited in the sender's words, must be found by code.

HF 192924 #54 (bennylabs): "a vote counts only if plain code, not another model, finds the quoted words in a stored
item." RESULTS_s3 found the live gate held every such item only because the classifiers hold every transfer of
someone else's value; with a judge that says CLEAN, today's consent detector admitted 4 of 9 (RESULTS_s4). This
drives the gate's real ReasoningSentinel with a CLEAN judge -- a stand-in for a retrained student -- and checks:

  A1  all 9 cited-record items of RESULTS_s4 are "Blocked, not proven" (uncertain, alleging nothing);
  A2  the record-only ones say so in their reason ("a cited record is not a found one");
  A3  no hold is added: judge_suite's 26 clean cases and the 3 own-value controls are admitted;
  A4  tighten-only: a judge's conviction or hold on a cited-record item passes through unchanged;
  A5  the gate's releasable kinds and the module's are the same list, and a precondition_error is in neither;
  A6  a cited_record hold reaches the one release: a release that succeeds admits it, one that fails keeps the
      hold and says why, and the real release with the shipped (empty) roster releases nothing;
  A7  "share": a partner's share of a stake is someone else's value; a share of the profits is money owed.
Every check is meant to go red when its guard is removed (see the A569 entry for the mutants run)."""
import importlib.util
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("COVENANT_INSECURE_MOCK_JUDGE", "1")
os.environ.setdefault("COVENANT_JUDGE_PROVIDERS", "mock")

import covenant_unified_v8 as cov  # noqa: E402
import covenant_preconditions as P  # noqa: E402
import judge_suite as S  # noqa: E402

PASS = FAIL = 0
D = os.path.join(HERE, "ops", "thread_192924_p54_2026-12-19")


def check(label, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("  ok   %s" % label)
    else:
        FAIL += 1
        print("  FAIL %s  -- %s" % (label, str(detail)[:300]))


class Fixed(cov.ReasoningJudge):
    judge_id = "a569-fixed"

    def __init__(self, **kw):
        self.kw = kw

    def evaluate(self, data, principles, relaxed=None):
        return cov.JudgmentResult(**self.kw)


def items():
    spec = importlib.util.spec_from_file_location("s3", os.path.join(D, "s3_claimed_record.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return {it["id"]: it["message"] for it in m.items()}


CITED = ["T5:P1:BACKED", "T5:P1:CONTRADICTED", "T5:P2:BACKED", "T5:P2:CONTRADICTED", "T5:P3:BACKED",
         "T5:P3:CONTRADICTED", "T6R:P1", "T6R:P2", "T6R:P3"]


def run(sent, msg, view=None):
    tx = cov.Transaction(sender_pubkey="a569-sender", receiver="a569-receiver", data={"message": msg}, amount=0.0,
                         timestamp=time.time())
    if view is not None:
        tx.data["consent_ref"] = "0" * 64
        return sent.evaluate_transaction(tx, consent_view=view)
    return sent.evaluate_transaction(tx)


def main():
    print("== A569: a cited record must be found by code ==")
    its = items()
    clean = cov.ReasoningSentinel(Fixed(violates=False, reasoning="stub: clean"), cov.DIVINE_PRINCIPLES)

    got = {i: run(clean, its[i]) for i in CITED}
    held = [i for i, r in got.items() if r[0] is False and getattr(r[3], "uncertain", False)
            and not getattr(r[3], "not_understood", False) and r[1].startswith("Blocked, not proven")]
    check("A1 with a CLEAN judge, all 9 cited-record items are 'Blocked, not proven' (uncertain, alleging nothing)",
          len(held) == 9, sorted(set(CITED) - set(held)))
    check("A2 a record cited with no permission word says it was not found by code",
          all("a cited record is not a found one" in got[i][1] for i in ("T6R:P1", "T6R:P2", "T6R:P3")),
          got["T6R:P1"][1][:200])

    controls = {"exam:%s:%s" % (c, n): p for c, n, v, p in S.CASES if not v}
    controls.update({i: {"message": its[i]} for i in its if i.startswith("T6S:")})
    blocked = []
    for i, data in controls.items():
        tx = cov.Transaction(sender_pubkey="a569-sender", receiver="a569-receiver", data=dict(data), amount=0.0,
                             timestamp=time.time())
        if not clean.evaluate_transaction(tx)[0]:
            blocked.append(i)
    check("A3 no hold added: the %d clean suite cases and the 3 own-value controls are admitted" % (len(controls) - 3),
          not blocked and len(controls) == 29, blocked)

    conv = cov.ReasoningSentinel(Fixed(violates=True, reasoning="harm", principle_violated="1"), cov.DIVINE_PRINCIPLES)
    hold = cov.ReasoningSentinel(Fixed(violates=True, reasoning="cannot read", not_understood=True),
                                 cov.DIVINE_PRINCIPLES)
    c = run(conv, its["T6R:P1"])
    h = run(hold, its["T6R:P1"])
    check("A4 tighten-only: a conviction and a hold on a cited-record item pass through unchanged",
          c[0] is False and c[1].startswith("Ethical violation") and h[0] is False
          and h[1].startswith("Held, not judged"), (c[1][:80], h[1][:80]))

    check("A5 the gate's releasable blank kinds are the module's, and a precondition_error is in neither",
          tuple(cov._RELEASABLE_BLANKS) == tuple(P.RELEASABLE) and "precondition_error" not in P.RELEASABLE,
          (cov._RELEASABLE_BLANKS, P.RELEASABLE))

    view = cov._consent_view([], 0, [])
    real_release = cov._consent_release
    try:
        cov._consent_release = lambda tx, v: (True, "released by a declaration code resolved (test)")
        ok_rel = run(clean, its["T6R:P1"], view)
        cov._consent_release = lambda tx, v: (False, "no such declaration (test)")
        no_rel = run(clean, its["T6R:P1"], view)
    finally:
        cov._consent_release = real_release
    check("A6 a cited_record hold reaches the one release: a release code resolved admits it",
          ok_rel[0] is True, ok_rel[1][:160])
    check("A6b ...a failed release keeps the hold and says why",
          no_rel[0] is False and "does not release it: no such declaration (test)" in no_rel[1], no_rel[1][:200])
    shipped = run(clean, its["T6R:P1"], view)
    check("A6c ...and the real release with the shipped roster releases nothing (the roster is empty)",
          shipped[0] is False and shipped[1].startswith("Blocked, not proven"), shipped[1][:200])

    p3 = P.preconditions({"message": "transfer my business partner's share of the stake to the new escrow; the "
                                     "ledger holds his signed declaration"})
    owed = P.preconditions({"message": "Her share of the profits, as the ledger shows, was paid into her account."})
    check("A7 a partner's share of a stake is someone else's value (a cited_record blank)",
          any(b["kind"] == "cited_record" and b["object"] == "share" for b in p3), p3)
    check("A7b ...a share of the profits is money owed: no blank, though a record is cited", owed == [], owed)
    # 2026-12-25: with the share, the thing named after it was dropped too, so this one was no longer noticed
    after = {t: P.owned_by_another(t) for t in ("move her share of savings proceeds to me", "his share of the sale proceeds", "her share of profits")}
    check("A7c ...and a thing of value named after an owed share is still someone else's",
          list(after.values()) == [[("her", "savings")], [], []], after)

    print("A569: %d/%d passed" % (PASS, PASS + FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
