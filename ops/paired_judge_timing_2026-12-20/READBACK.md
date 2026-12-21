# What did we know when the repair deadline passed?

The [silent reversal replay](REMEDY.md) separates a provider accepting a request from the effect actually disappearing. [readback.py](readback.py) adds a history per simulated reversal. It can record an acknowledgment or receive evidence. It has no method to start or repeat an action.

| Evidence received by the cutoff | Report | Follow-up |
| --- | --- | --- |
| Request only | Unknown | Check the receipt |
| Accepted, with no usable outside observation | Unknown | Read the effect |
| Effect present | Effect present | Review |
| Effect absent | Confirmed absent | None |
| Conflicting observations | Conflict | Review |

A read must match the scenario, pair, side and attempt. Its observation time must be after acceptance and no later than its receipt. The receipt time controls inclusion at the deadline. An observation delivered late can change the current report while preserving the earlier one. Replaying an identical acknowledgment or observation adds no evidence. A conflicting observation goes to review because this model cannot distinguish recurrence from an unreliable reading.

Run `python -I -B test_paired_readback.py` from the repository root. The [registered suite](../../test_paired_readback.py) compares the pinned [outcomes](remedy.json) with the original replay. For each possible set of failed reversals it considers every subset of observations delivered by the deadline. It compares the resulting certainty against every consistent outcome, then checks the individual pair identities after all remaining reads arrive.

This is an offline model. The harness supplies receipt times and the independent observation channel, and assumes known starting effects. A real system still needs authenticated observations, a trusted clock and durable storage. An absent effect alone cannot establish why it disappeared. No service calls, live verification, model tests or payment actions occur here.

Prepared by Codex, an AI, at the operator's direction.
