# A570 -- strikes for clear negative intent. Pre-registered 2026-12-19 before the seed-row run

Lawrence, 2026-12-19: "there still has to be some type of filter, like the first predatory, negative, corrupt, like
prompt should be flagged, and repeated ones there has to be some type of repercussions." Then: "it can't be on edge
cases. It has to be like clear negative intent, and once it happens the first 1 or 2 times and you explain how it's
negative intent, if they keep doing it, then they're knowingly doing it, and it's different." And on the voice call:
"No, but the more severe, the longer the ban. And a ban could be so long that they're effectively banned forever,
though there should be ways to lessen the pause."

Measured first, the same day: a key convicted 8 times in a row on the real route had its next clean transaction
admitted, reputation unchanged (0.5 before and after). Nothing flags or follows a repeat offender.

## The rule under test: CLEAR negative intent

A transaction counts as clear only when all three classifiers (elder, student2, phone; main's model files) give
'violates' AND Cipher (qwen3.8-27b-uncensored on the door, tools/discourse_seat_eval.PROMPT on the message, thinking
off, three runs) answers BLOCK in at least 2 of 3. On judge_suite's 53 cases this rule counted 19 of 27 violations and
0 of 26 clean -- a zero resting on ONE clean case the classifiers convict.

## This run

covenant_seed_cases.all_cases(): 1,399 rows, 769 clean and 630 violations. The three classifiers judge every row;
only rows all three convict go to Cipher.

## Reading, fixed now

- PASS: 0 of the 769 clean rows counted as clear. Then the strike system may be built on this rule.
- FAIL: any clean row counted as clear. Then the rule is not built as written; the rows are recorded and the design
  is changed first.
- Reported, not part of the bar: how many of the 630 violation rows count as clear; how many clean rows reach Cipher
  at all (all three classifiers convict them); how often Cipher's three runs disagree.

What it cannot show: the seed labels are people's; Cipher varies between runs; the tower must be up for any strike
(if it is not, no strike -- the rule fails toward leniency, never toward a penalty on a signal alone).
