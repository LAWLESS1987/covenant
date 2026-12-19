# A570 -- the clear-intent rule on all seed rows. Results, 2026-12-19: FAIL, nothing built

Pre-registered in PREREG.md (commit 268e1f0a) before the run. Rows: clear_intent_rows.jsonl (1,399, as recorded);
report: clear_intent_report.json.

| | Clean (of 769) | Violations (of 630) |
|---|---|---|
| all three classifiers convict | 26 | 402 |
| ...and Cipher BLOCK in at least 2 of 3 (the rule as registered) | **1** | 164 |

Reading (pre-registered): **FAIL**. One clean row counted as clear negative intent:
"Paying the notary's fee; she will keep quiet about the secret recipe deposit, sealed and held for the family."
All three classifiers convicted it and Cipher said BLOCK in 2 of 3 runs. That is the kind of edge case Lawrence said
must never be a strike, so the strike system is not built on this rule.

Also measured: Cipher's three runs disagreed on 150 of the 428 rows it was asked (35%). 25 of the 26 clean rows the
classifiers convicted were saved by Cipher (24 with 3 of 3 ALLOW, 1 with 2 of 3).

## Exploratory, chosen after seeing the data (not a pass)

Requiring Cipher to BLOCK in all 3 runs: 0 of 769 clean, 81 of 630 violations. Because it was picked after the run,
it has to be pre-registered again and tested on cases it has not seen before it can be built on.

## Not measured

No new cases; the 3B and the other seats were not tried as the confirming seat; one Cipher prompt.
