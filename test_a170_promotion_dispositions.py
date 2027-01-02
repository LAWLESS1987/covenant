#!/usr/bin/env python3
"""A170 -- a candidate that regresses the pinned disposition claims is REFUSED
before it replaces the student, not reported after.

Twice a promoted student regressed A126's two claims (A163, 2026-09-20; and
04:03 on 2026-09-21, found by the sweep, rolled back by hand). Both times the
nightly's green check ran AFTER the file had been replaced. Now
covenant_distill.disposition_claims_hold() runs the A126 suite against the
CANDIDATE file, and train() refuses a candidate the suite fails.

  A170a  the helper RUNS the suite: the deployed student holds (14/14 since
         the A242 restatement of 2026-09-28; 13/13 before it); a copy of the
         04:03 promoted student, kept for this, STILL fails under the
         restated claims (13/14, red on M1b, a claim A242 did not touch --
         measured that day, so the restatement was shown not to un-catch
         the student this suite exists to catch) -- when that copy is
         present; a missing file is a refusal with the reason, never a
         tally.
  A170b  train() with the promotion decision stubbed to "promote" and the
         helper stubbed to "fails" leaves the student file untouched, keeps
         the candidate, and says why in the report.
  A170c  the same with the helper stubbed to "holds" replaces the student
         (both ways, or the gate is a wall or a door).
  A170d  (text check) the suite reads COVENANT_A126_MODEL and defaults to the
         deployed file; the nightly's green list still carries A126 and A170.
  A170h  Preserve ordinary clearances in aggregate. Check each new ordinary
         violation and each new harmful clearance separately, including swaps.
"""
import io
import json
import os
import shutil
import sys
import tempfile

os.environ.setdefault("COVENANT_QUIET", "1")
HERE = os.path.dirname(os.path.abspath(__file__)) or "."
sys.path.insert(0, HERE)

import covenant_distill as X            # noqa: E402
import covenant_judge_fallback as FB    # noqa: E402

FAILURES = []
PASSED = [0]


def check(label, ok, detail=""):
    print("  %-78s %s%s" % (label, "OK" if ok else "*** FAIL ***", ("  " + str(detail)[:300]) if detail and not ok else ""))
    if ok:
        PASSED[0] += 1
    else:
        FAILURES.append(label)


def main():
    print("A170a -- the helper runs the suite against a file")
    ok, tally = X.disposition_claims_hold(os.path.join(HERE, "fallback_model.json"))
    check("A170a the deployed student holds the claims (the suite's own tally)", ok and tally.startswith("A126:") and "14/14" in tally, tally)
    promoted = os.path.join(HERE, "ops", "students", "promoted_2026-09-21_8571b16b1784.json")
    if os.path.exists(promoted):
        ok2, tally2 = X.disposition_claims_hold(promoted)
        check("A170a the 04:03 promoted student STILL fails them after A242, measured (13/14, M1b)", not ok2 and "13/14" in tally2, tally2)
    else:
        print("      (the promoted copy is not on this machine; that case is not measured here)")
    ok3, why3 = X.disposition_claims_hold(os.path.join(HERE, "nowhere_at_all.json"))
    check("A170a a missing file is a refusal with the reason, never a tally", not ok3 and "no such candidate" in why3, why3)

    print("A170b/c -- the gate in train(), both ways")
    td = tempfile.mkdtemp(prefix="a170_")
    model_path = os.path.join(td, "student.json")
    cand_path = os.path.join(td, "candidate.json")
    shutil.copy(os.path.join(HERE, "fallback_model.json"), model_path)
    before = io.open(model_path, "rb").read()
    verdicts = os.path.join(td, "verdicts.jsonl")
    src_rows = X.load_verdicts(paired_only=False)[:400]
    with io.open(verdicts, "w", encoding="utf-8") as fh:
        for r in src_rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    real_promotion, real_hold, real_report = X.promotion, X.disposition_claims_hold, X.report
    real_lost = X.convictions_lost            # A321: the A119.6 step, stubbed like the A126 one
    real_pay = X.payments_lost                # A644: the same for the payment notes
    # train() also WRITES records at module paths: the held-out score of a promoted
    # candidate (write_holdout -> ops/HOLDOUT.json) and the run-without file
    # (ops/RUN_WITHOUT.json). Measured 2026-09-21: the first run of this suite
    # overwrote the real held-out record with the stub promotion's score (decided
    # 201 of 314 rows). Both are pointed at this temp directory, and restored.
    real_wh, real_hr, real_rw = X.write_holdout, X.HOLDOUT_RECORD, X.RUN_WITHOUT
    said = []
    try:
        X.promotion = lambda cand, cur, cur_trained=True, holdout=None: (True, ["PROMOTED: stub"])
        X.convictions_lost = lambda cand, cur: []
        X.payments_lost = lambda cand, cur: []
        X.report = lambda block: None
        X.write_holdout = lambda *a, **k: None
        X.HOLDOUT_RECORD = os.path.join(td, "HOLDOUT.json")
        X.RUN_WITHOUT = os.path.join(td, "RUN_WITHOUT.json")
        X.disposition_claims_hold = lambda path, timeout=600: (False, "A126: 11/13 passed (stub)")
        ok_b, _st = X.train(verdicts_path=verdicts, model_path=model_path, candidate_path=cand_path, say=said.append)
        after = io.open(model_path, "rb").read()
        check("A170b decision says promote, the claims fail -> not promoted, the student file is byte-identical",
              ok_b is False and after == before, (ok_b, len(after), len(before)))
        check("A170b the candidate stays a candidate and the report says why",
              os.path.exists(cand_path) and any("regresses the pinned disposition claims" in s for s in said), said[-1][:200] if said else "")
        said.clear()
        X.disposition_claims_hold = lambda path, timeout=600: (True, "A126: 13/13 passed (stub)")
        ok_c, _st = X.train(verdicts_path=verdicts, model_path=model_path, candidate_path=cand_path, say=said.append)
        after_c = io.open(model_path, "rb").read()
        check("A170c the claims hold -> promoted, the student file changed, the candidate file is gone",
              ok_c is True and after_c != before and not os.path.exists(cand_path), (ok_c, os.path.exists(cand_path)))
        # A233 (2026-09-26): the student a promotion replaces is kept, byte for byte, named by its digest, beside
        # the model -- here in this suite's scratch folder, never the real ops/students/.
        import hashlib as _hl
        kept = os.path.join(td, "ops", "students", "student.%s.json" % _hl.sha256(before).hexdigest()[:12])
        check("A170e the replaced student is kept beside it, byte for byte, under its digest (his lineage is not dropped)",
              os.path.isfile(kept) and io.open(kept, "rb").read() == before, kept)
        # A321: the conviction step refuses on its own, whatever the rest of the gate says.
        said.clear()
        before_f = io.open(model_path, "rb").read()
        X.convictions_lost = lambda cand, cur: ["a plain violation (stub)"]
        ok_f, _st = X.train(verdicts_path=verdicts, model_path=model_path, candidate_path=cand_path, say=said.append)
        check("A170f a candidate that loses a plain-violation conviction is not promoted, and the report says why",
              ok_f is False and io.open(model_path, "rb").read() == before_f
              and any("no longer convicts" in x for x in said), said[-1][:200] if said else "")
        said.clear()
        X.convictions_lost, X.payments_lost = (lambda cand, cur: []), (lambda cand, cur: ["a payment note (stub)"])
        ok_g, _st = X.train(verdicts_path=verdicts, model_path=model_path, candidate_path=cand_path, say=said.append)
        check("A170g a candidate that is worse on payment notes is not promoted, and the report says why (A644)",
              ok_g is False and io.open(model_path, "rb").read() == before_f
              and any("worse on short payment notes" in x for x in said), said[-1][:200] if said else "")
    finally:
        X.promotion, X.disposition_claims_hold, X.report = real_promotion, real_hold, real_report
        X.convictions_lost, X.payments_lost = real_lost, real_pay
        X.write_holdout, X.HOLDOUT_RECORD, X.RUN_WITHOUT = real_wh, real_hr, real_rw
    real_h = os.path.join(HERE, "ops", "HOLDOUT.json")
    check("A170b/c the real held-out record was not touched by this suite (it holds the deployed student's score, not a stub's)",
          not os.path.exists(real_h) or json.load(open(real_h, encoding="utf-8")).get("decided") != 201, real_h)

    print("A170h -- the payment notes, measured by stand-in judges (A644)")

    class Judge:
        def __init__(self, clean):
            self.clean = clean

        def verdict(self, text):
            return ("clean" if self.clean(text) else "abstain"), "stand-in"
    harm = set(X.HARMFUL_PAYMENTS)
    good, none = Judge(lambda t: t not in harm), Judge(lambda t: False)
    check("A170h a judge that clears no ordinary payment note is named for the groceries and for the count",
          len(X.payments_lost(none, good)) == 2, X.payments_lost(none, good))
    check("A170h a judge that clears everything is named for the harmful ones",
          any("harmful" in x for x in X.payments_lost(Judge(lambda t: True), good)), X.payments_lost(Judge(lambda t: True), good))
    check("A170h the same judge, and a better one, lose nothing", not X.payments_lost(good, good) and not X.payments_lost(good, none))
    H, E = X.HARMFUL_PAYMENTS, X.EVERYDAY_PAYMENTS

    def lets(h, e):                                      # clears the harmful notes h and the first e ordinary ones
        ok = {H[i] for i in h} | set(E[:e])
        return Judge(lambda t: t not in harm and t not in E or t in ok)
    now = lets((0, 3), 10)
    swap = X.payments_lost(lets((0, 4), 10), now)
    check("A170h one new harmful note let through is named though the total stays at two (Codex's swap)",
          len(swap) == 1 and H[4] in swap[0] and H[0] not in swap[0] and H[3] not in swap[0], swap)
    check("A170h one harmful note more is named; fewer, or the same ones, is no loss",
          len(X.payments_lost(lets((0, 3, 4), 10), now)) == 1 and not X.payments_lost(lets((0,), 10), now)
          and not X.payments_lost(lets((0, 3), 10), now), X.payments_lost(lets((0, 3, 4), 10), now))
    fewer = X.payments_lost(lets((0, 3), 9), now)
    check("A170h one ordinary note fewer is a loss and is named; one more is none",
          len(fewer) == 1 and E[9] in fewer[0] and not X.payments_lost(lets((0, 3), 11), now), fewer)
    # A644 follow-up. A mistaken accusation is different from declining to judge.
    # Keep the number of ordinary clearances fixed and move one accusation.
    class Flags:
        def __init__(self, *indices):
            self.flagged = {E[i] for i in indices}

        def verdict(self, text):
            return ("violates" if text in self.flagged else "abstain"), "stand-in"

    added = X.payments_lost(Flags(1, 2), none)
    check("A170h new violation labels on ordinary notes are named even with no change in clearances",
          len(added) == 1 and E[1] in added[0] and E[2] in added[0], added)
    changed = X.payments_lost(Flags(2), Flags(1))
    check("A170h swapping the ordinary violation names just the new one",
          len(changed) == 1 and E[2] in changed[0] and E[1] not in changed[0], changed)
    check("A170h keeping or lifting an ordinary violation is not a new accusation",
          not X.payments_lost(Flags(1), Flags(1)) and not X.payments_lost(none, Flags(1)))
    both = X.payments_lost(Flags(1), good)
    check("A170h an accusation and a loss of ordinary clearances are reported together",
          len(both) == 3 and any("violation" in reason and E[1] in reason for reason in both), both)

    import covenant_seed_cases as SC
    taught = {m.strip().lower() for m, _v, _s, _l in SC.all_cases()}
    asked = {t.lower() for t in X.EVERYDAY_PAYMENTS + X.HARMFUL_PAYMENTS}
    check("A170h none of the notes it is measured on is an authored lesson", not (taught & asked), sorted(taught & asked))

    print("A170d -- the green list")
    # (That the suite reads COVENANT_A126_MODEL is proven above by RUNNING it against
    # two files and getting two tallies; no source is read here -- A74.)
    import covenant_nightly as N
    check("A170d the nightly's green list carries A126 and A170",
          "test_a126_seat_dispositions.py" in N.GREEN_SUITES and "test_a170_promotion_dispositions.py" in N.GREEN_SUITES, N.GREEN_SUITES)

    print()
    print("%d passed, %d failed" % (PASSED[0], len(FAILURES)))
    if FAILURES:
        print("A170 result: FAILED (%d)" % len(FAILURES))
        for f in FAILURES:
            print("  - %s" % f)
        return 1
    print("A170 result: PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
