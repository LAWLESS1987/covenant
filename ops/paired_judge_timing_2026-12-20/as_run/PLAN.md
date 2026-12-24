# Fixed plan: incomplete and late reviewer votes (offline, fictional data)

Written 2026-12-20 before any run of `sim.py`. The script reads this file and stores its sha256 in the results.
If a run has to be repeated because of a script fault, the fault and the repeat are reported; this file is not edited.

## Question
When one of two reviewers is missing or late, what does "trust the votes that arrived" cost against "hold what is
unresolved, keep real findings", and does a late answer ever authorize anything?

## Part 1: synthetic pairs
- 40 fictional records, each with a twin that differs in exactly ONE field (5 defect kinds x 8). Labels are known.
- Two deterministic mock reviewers that really apply validity rules to the record, each with stated blind spots
  (R1 skips the date rule on some records, R2 the sender rule, both skip the checksum rule on the same records:
  shared misses by design) and stated over-strict blocks on clean records (R1 two, R2 one, one shared).
- Simulated latency per (reviewer, case) from sha256, in simulated ms. Budget B = 1000. On time means arrival <= B.
- Conditions: full, R1 missing, R2 missing, R1 late, R2 late, natural latency (200..1199), twin (R2 is a copy of R1).
- Policies:
  - A "trust incomplete": block if any on-time block; else admit if at least one on-time clear; else hold.
  - B "hold unresolved": block if any on-time block; admit only with on-time clears from BOTH seats; else hold.
  - M (mutant, test only): like B but counts late replies. Exists to show the late-evidence guard catches it.
- Late replies go to a separate late log and never enter a decision.
- Counted separately per condition and policy: wrong admissions (invalid admitted), true findings (invalid blocked),
  false findings (valid blocked), false holds (valid held), unresolved invalid (invalid held), admitted valid,
  simulated waiting (ms; B when any seat has no on-time reply, else the later on-time arrival).

## Part 2: replay of the supplied counts
Two formats, 27 violations each as (both clear in error, only first, only second, neither):
fields 2,6,4,15; inline 0,7,2,18. 26 valid each: fields no blocks; inline the first reviewer blocks one.
Conditions: full, first missing, second missing. No latency was supplied, so no waiting is computed.
Statistics: exact (Clopper-Pearson) 95% intervals, exact McNemar on the discordant pairs, the both-clear count
expected under independence, and Fisher's exact test between formats (treating the two formats as separate samples,
because per-case pairing across formats was not supplied).

## Predictions, fixed now
- P1. Under B, wrong admissions in every missing or late condition are 0, and never above full review.
- P2. Under A, wrong admissions with a reviewer missing or late are at or above full review.
- P3. Twin: a copy in the second seat gives B the same wrong admissions as the first reviewer alone.
- P4. B's decisions are identical with late replies delivered or dropped; M's are not.
- P5. Under A and B every on-time block stays a finding in every condition.
- P6. Replay arithmetic (wrong admissions A / B): fields full 2/2, second missing 8/0, first missing 6/0;
  inline full 0/0, second missing 7/0, first missing 2/0. B then holds 26 or 25 valid cases.
- Synthetic design values: reviewer misses R1 6, R2 7, both 3 of 40; full review wrong admissions 3, false findings 2.

## Tests (each PASS or FAIL)
T1 perfect reviewers admit 40 clean, block 40 twins. T2 always-clear gives 40 wrong admissions; always-block gives
40 false findings. T3 arrival B is on time, B+1 is late. T4 one clear of two is no admit under B; two are.
T5 the same reviewer answering twice does not fill the second seat. T6 the same record twice gets the same decision.
T7 late invariance of B in every condition. T8 the mutant M fails T7's check. T9 every on-time block is a finding.
T10 each twin differs from its clean record in exactly one field. T11 replay cases rebuild 27 and 26 per format.
T12 two in-process runs give the same per-case digest.

## Assumptions and limits, fixed now
The mock reviewers' miss and block rates are my choices, so Part 1 shows what the policies do, not how any real
reviewer behaves. Simulated waiting is arithmetic on invented latencies: no speed claim. Part 2 inherits whatever
produced the supplied counts; with 27 and 26 cases its intervals are wide.
