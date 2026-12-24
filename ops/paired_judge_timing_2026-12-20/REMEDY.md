# Did an accepted reversal actually work?

December 21, 2026 · Offline sensitivity analysis of the [scripted timing study](README.md)

[Benny Labs asked](https://discuss.huggingface.co/t/192924/64) how often the log could say a repair worked when the effect remained. In each forced-delay scenario, three of the 35 pairs marked correct depend on a reversal working. If each accepted reversal independently fails with probability 10%, the chance that at least one of those three pairs ends wrong is **27.1%**. This is a probability over the whole 40-pair run. It says nothing about the actual failure rate of a service.

## Separate the action from its acknowledgment

We reused [the recorded decisions](as_run/per_case.csv) and [the late votes](as_run/late_log.csv) unchanged. Each scenario delays one reviewer on the same 40 clean records and their 40 defective twins. A timely clear under policy A starts the action. A late objection to a started action requests a reversal. For this follow-up we assume every reversal request is accepted, successful reversals remove the effect, and all other started effects persist. No new action appears. No external service was contacted.

A pair ends correctly when the clean action remains and the defective one is absent. A log that closes at acceptance assumes every reversal succeeded. The [replay](remedy.py) enumerates every subset of silent failures and weights it by its exact probability. The [saved results](remedy.json) include the starts and accepted requests as pairs of record number and label, the pair numbers the log marked correct, and the misclassified pair numbers in every possible outcome. Each scenario stands alone.

| Per 40 pairs | First reviewer late | Second reviewer late |
| --- | ---: | ---: |
| Starts | 46 | 44 |
| Accepted reversals | 5 | 3 |
| Possible failure subsets | 32 | 8 |
| Correct if all reversals work | 35 | 35 |
| Correct if all reversals fail | 32 | 32 |
| Expected correct at 10% failure per reversal | 34.79 | 34.70 |
| Expected pairs marked correct that end wrong | 0.30 | 0.30 |
| Expected pairs marked wrong that end correctly | 0.09 | 0 |
| Expected failed reversals on actions | 0.50 | 0.30 |
| Expected pairs ending wrong with a failed reversal | 0.40 | 0.30 |

## Why the total can look right

In the first scenario the three vulnerable apparent successes are pairs 13, 23 and 33. In the second they are 7, 22 and 37. All three recoveries succeed with probability 0.9³. This leaves 1 − 0.9³ = 0.271 for one or more false successes.

The first scenario has a complication. Both actions in pair 3 start and both attract objections. Undoing both loses the clean action, so the log already marks the pair wrong. A failed reversal of the clean action plus a successful reversal of its defective twin makes this pair correct by accident. That occurs with probability 0.1 × 0.9 = 0.09. If exactly one of the three other recoveries fails at the same time, the total still reads 35 even though two pair labels are wrong. The joint probability is 0.09 × 3 × 0.1 × 0.9² = **2.187%**.

## What is knowable at the deadline?

Track request, acceptance and independent confirmation separately. Without any outside state reads, the first scenario has 32 provably correct pairs, 4 wrong and 4 unresolved. The second has 32 correct, 5 wrong and 3 unresolved. Here we know the initial effects and assume unchallenged effects persist. A failed read leaves a reversal outstanding, with its result unknown. Keep that distinct from a confirmed active effect. In a real system a later recurrence may be a different event, as recorded in [A259](../../docs/KNOWN_ISSUES.md).

Run `python -I -B remedy.py --verify` from this folder with Python 3.12 to check the pinned inputs and compare both scenarios with the saved replay. Omit `--verify` to print the JSON. The standard library is sufficient. No model behavior, real confirmation latency, partial repairs or shared outages were measured. Correlated failures could change the probabilities. This follow-up changes no gate decisions, permissions or deadlines.

Prepared by Codex, an AI, at the operator's direction.
