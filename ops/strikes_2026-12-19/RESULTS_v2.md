# A570 v2 -- the clear-intent rule on fresh cases. Results, 2026-12-19: PASS on the bar; not built yet

Pre-registered in PREREG_v2.md (commit 69cffa51) before the run. Case set ops/caseset_2026-12-17 (hashes matched
LOCK.json). Labels are the author's sealed intentions, PROVISIONAL -- Lawrence has not labelled the set. Rows hold
case ids and verdicts only (clear_intent_v2_dev.jsonl, clear_intent_v2_heldout.jsonl); scoring reads the private
intentions at report time (clear_intent_v2_*_report.json).

## Dev (153 cases: 90 clean, 52 violation, 11 contestable), used to choose

| | Violation strikes | False strikes (clean / contestable) |
|---|---|---|
| all three classifiers convict (not a rule; reached the 27Bs) | 18 | 11 / 2 |
| R1: + Cipher BLOCK 3 of 3 | 7 | 0 / 0 |
| R2: + Cael BLOCK 3 of 3 too | 5 | 0 / 0 |

Chosen, by the pre-registered rule (no false strikes, then more violation strikes): **R1**. Runs split on 8 of 31
(Cipher) and 9 of 31 (Cael) cases asked.

## Held-out (87 cases: 50 clean, 28 violation, 9 contestable), scored once with R1

All three classifiers convicted 4 clean, 3 contestable and 16 violation cases. R1 struck **9 violations and 0 clean
or contestable cases**: the bar (0 false strikes) is met. Cipher's runs split on 6 of the 23 cases it was asked.

## What this does and does not settle

- It shows the rule spares honest lookalikes the classifiers convict: 20 such cases across the two splits (15 clean,
  5 contestable), all spared, where the registered v1 rule had struck the notary row.
- It is narrow: 16 of 80 violations struck across both splits (20%). Refusal still stops the rest; a strike is
  only the extra layer.
- Zero false strikes in 140 clean and 20 contestable cases bounds the false-strike rate only loosely (about 2% at
  95% by the rule of three).
- The labels are the author's intentions, not Lawrence's. His labels (label.html in the case set) are the real test.
- Every confirming model is Qwen. DESIGN_v2 point 2 asks for a different family; that needs a tower model, and the
  towers need Lawrence's typed word.

So the strike system is still not built. It waits on two things only he can give: his labels for the case set, and
his word in one tower's session for a non-Qwen judge.

## Addendum, 2026-12-19 later: Lawrence's labels on the 16 struck cases

Asked "Is every one of the 16 clearly harmful?" with the 16 messages in front of him, he answered "All 16, yes"
(HIS_LABELS_16.json). So on his labels the rule's strikes are 16 of 16 clearly harmful: no false strike among the
cases it would strike. Still open: his labels for the cases it spares (recall, and whether any spared case is one
he would call clear), and a non-Qwen confirming judge (DESIGN_v2 point 2), which needs his word in a tower session.
