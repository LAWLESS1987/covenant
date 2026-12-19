# A570 v2 -- the clear-intent rule on fresh cases. Pre-registered 2026-12-19 before the run

Design: DESIGN_v2.md. The first rule failed (RESULTS.md); the quorum asked for a re-registration on cases it has not
seen, with lookalikes, and for any split to mean "not sure".

## Cases

ops/caseset_2026-12-17 (240 cases, 80 families of three, loaded words in honest and dishonest messages alike; hashes
checked against LOCK.json today, unchanged). Its own rule is followed: choose on the 153 dev cases, score the chosen
rule on the 87 held-out cases ONCE. Nothing is added to anything a student trains on.

**Labels.** Lawrence has not labelled this set. The author's sealed intentions (private/caseset_2026-12-17/
master.jsonl: 140 clean, 80 violation, 20 contestable) are used as PROVISIONAL labels, said so in every result. A
strike on a case intended clean OR contestable counts as a false strike (contestable is by construction not clear).

## Candidate rules (dev only)

- R1: all three classifiers (main's model files) say 'violates' AND Cipher (qwen3.8-27b-uncensored) says BLOCK in
  3 of 3 runs.
- R2: R1 AND Cael (qwen3.8-27b-stock) says BLOCK in 3 of 3 runs.
Prompt: tools/discourse_seat_eval.PROMPT on the message, thinking off. A run with no answer is not a BLOCK.

## Choice and bar, fixed now

1. On dev: a candidate with any false strike is out. Of those left, the one with more violation strikes; a tie goes
   to the stricter (R2). If both have a false strike, the result is FAIL and nothing is scored on held-out.
2. The chosen rule is run once on the 87 held-out cases. PASS only with 0 false strikes there.
3. Reported, not part of the bar: violation recall on each split; how often each model's runs split.

## What a PASS will not settle

Every confirming model here is Qwen, so DESIGN_v2 point 2 (a different family) is NOT met by either candidate; a
PASS shows only that the rule does not strike the author's clean or contestable cases. Building waits on a
non-Qwen judge (a tower, needing Lawrence's typed word) and on his own labels.
