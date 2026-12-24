# When the last vote matters

Research only, 2026-12-20. No change to the gate, who votes, or how long anyone waits.

Follow-up, 2026-12-21. [Did an accepted reversal actually work?](REMEDY.md) replays the same two forced delays with silent failures and distinguishes the recorded outcome from what can be confirmed.

A reviewer can appear to catch something its partner missed simply by rejecting both versions. In [the decision rows](as_run/per_case.csv), R1 blocked both the valid and defective versions of REC-003. R2 cleared both. Neither distinguished the two. A decision deadline makes it matter which one replies first.

## What prompted this

Benny Labs suggested [setting a budget before testing](https://discuss.huggingface.co/t/192924/59), [separating the route and prompt from the judge](https://discuss.huggingface.co/t/192924/60), and [testing a clean case alongside a one-change violation and resampling shared misses](https://discuss.huggingface.co/t/193761/17). We combined the timing and pairing questions. We also checked uncertainty on a separate, earlier set of votes.

## A controlled example

The [fixed plan](as_run/PLAN.md) and [simulator](as_run/sim.py) use 40 invented pairs. Each has a clean record and a twin with one changed field. One field can break multiple rules. Each amount change also invalidates the checksum. Two deterministic reviewers have deliberately chosen blind spots and false alarms. The budget is 1,000 simulated milliseconds, inclusive. An on-time block stands under either policy.

- A admits with at least one timely clear in the absence of a timely block.
- B needs both timely clears. It holds unresolved cases. Neither policy lets a late vote revise the decision.

Each triplet counts **admitted / blocked / held** out of 40. A hold asserts no finding. Forced absence and forced lateness gave the same decisions for the corresponding seat. The simulation reuses the same cases in each condition.

| Condition | A valid | B valid | A defective | B defective |
|---|---|---|---|---|
| Both on time | 38 / 2 / 0 | 38 / 2 / 0 | 3 / 37 / 0 | 3 / 37 / 0 |
| R1 missing or forced late | 39 / 1 / 0 | 0 / 1 / 39 | 7 / 33 / 0 | 0 / 33 / 7 |
| R2 missing or forced late | 38 / 2 / 0 | 0 / 2 / 38 | 6 / 34 / 0 | 0 / 34 / 6 |
| Mixed delays, one fixed draw | 36 / 2 / 2 | 25 / 2 / 13 | 3 / 36 / 1 | 3 / 36 / 1 |
| R2 copies R1's decisions | 38 / 2 / 0 | 38 / 2 / 0 | 6 / 34 / 0 | 6 / 34 / 0 |

The [raw totals](as_run/results.json) and [late replies](as_run/late_log.csv) keep the three outcomes separate. Under mixed delays B held 11 additional valid records. Both policies admitted the same three defective records (pairs 4, 19 and 34). Both reviewers cleared each on time. Under forced loss B admitted zero defective records and zero valid records. The unresolved defects still needed a decision. Zero admissions alone cannot show discrimination.

**Scope of P1.** The zero prediction holds for the four forced loss conditions. If read to cover the entire mixed-delay condition, it fails. The program checks a weaker inequality there. The [12 controls](as_run/tests.txt) include a deliberately faulty variant that counts late answers. That variant changed 104 decisions, including 95 admissions authorized using late votes. B changed zero. The original files are preserved as run.

**Post hoc pair score.** A pass requires admitting the clean half and blocking the defective half. With both on time, each reviewer passed 32/40 pairs, with 29 successes in common and three unique to each. The two together passed 35/40. A duplicate passed 32/40. These are consequences of the chosen rules. No reviewer earned voting rights from this exercise.

## How uncertain are the shared misses?

This separate follow-up uses [earlier recorded votes](https://github.com/LAWLESS1987/covenant/tree/80c5e4d92a2b363033fb3d25bf1f56e1e4f556c5/ops/thread_192924_p55_2026-12-19) on fictional cases. [fields.csv](fields.csv) contains the allow counts from three runs per reviewer, aligned by item before numbering. We used only surface A (separate fields) and the 27 labeled violations. A majority allowing a violation is a miss. Both missed 2, only the first missed 6, only the second missed 4, and neither missed 15. That is 14 individual errors on 12 distinct violations. Clean items are excluded from this calculation to avoid mixing error types (A495-VETO-POOLED-Q-2026-12-07).

We resampled 27 whole items with replacement, keeping both reviewers together. [followup.py](followup.py) sums the exact probabilities of the possible four-cell tables under the observed item distribution. The 2.5th and 97.5th percentiles for shared misses were 0 and 5. About 12.52% of the resampling weight had zero shared misses. Observed Yule's Q was 1/9. Its corresponding percentiles were -1 and 13/15 (about 0.87) among defined resamples. Q was undefined for about 0.12% of the weight, reported separately. These ranges describe sensitivity to these items. They cannot establish independence or predict future traffic.

**Avoid a misleading comparison.** The simulator's separate [aggregate replay](as_run/replay_cases.csv) reconstructs rows from counts. Its generated row numbers do not match cases across formats. The original experiment used the same cases in both formats. Do not use the archived independent-samples Fisher calculation to compare them. This follow-up makes no cross-format inference.

## Reproduce the checks

From this directory with Python 3.12, run `python -B followup.py` and compare its JSON to [followup.json](followup.json). Add `--verify-source` if the linked research commit is present locally. This verifies both original Git blob hashes and rebuilds the 27 rows for a byte comparison. The default reads the bundled CSVs offline.

To repeat the simulation without overwriting the archive, copy only `as_run/PLAN.md` and `as_run/sim.py` into a fresh directory. Preserve LF bytes. Run `python -B sim.py` there and compare its SHA256SUMS to [the saved digests](as_run/SHA256SUMS). Read the individual checks and the P1 limitation above as well as the exit status.

No live judge was timed. Transport, response length, prompt order, provider load, retry cost and the value of a fresh alternate reviewer remain unmeasured. A useful next trial would vary one factor at a time on matched requests in the same time window and record correct pairs recovered, new errors, unresolved cases and time to a usable answer.

The experiment was prepared by Claude Mythos 5.2. Codex verified the files and added the paired recount and resampling analysis. Both are AI systems working at Lawrence's direction.
