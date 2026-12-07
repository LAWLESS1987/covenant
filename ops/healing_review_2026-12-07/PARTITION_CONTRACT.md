# Proposed partition-local improvement contract

Status: design for review; not wired, not validated on real separated machines. This is an additional scope requested during the healing review.

Principle: a node's ability to observe, learn, and test local improvements must not depend on a connection to another node. No disconnected node gains authority merely because it is disconnected. An individual node may decline participation. Local service recovery and shared ledger consensus are distinct state machines.

| During separation | On reconnection |
|---|---|
| Observe local service health, local failures and costs. Unknown is not failed or healthy. | Offer minimal, consented evidence with provenance; no private raw payloads by default. |
| Execute only existing locally authorized, reversible service remedies. Preserve cooldowns, attempt receipts and last-known-good versions. | Compare measured results and reproduce claims locally before adopting. |
| Generate and evaluate candidate improvements in a separate offline workshop with independently held checks. Record rejected and accepted experimental candidates. | Treat remote candidates as proposals, never instructions; respect refusal and local review. |
| Retain a local append-only tombstone and version history, independent of other nodes' availability. | Preserve concurrent histories, detect duplicate IDs with different content, and hold conflicts for explicit resolution. |
| Keep actions requiring unavailable quorum, external authorization, or shared-state finality pending. | Resolve under the existing ledger rules; never select a chain or discard dissent based only on a local optimization score. |

## Proposed falsification test (not yet run)

Use two separately enrolled consenting nodes, each with its own working directory, log store, test fixtures, and last-known-good source. No real funds, keys, public messages, production data, or live ledger state in the experiment. Freeze the input cases, acceptance criteria, and source hashes before execution.

- Baseline: each node can finish its offline checks while both are connected. Record actual starting versions, service state, and local histories.
- Isolate the two nodes from each other and any remote evaluator using a disposable test environment. Establish lack of connectivity independently; do not use just the application's health report.
- Inject different benign, reversible fixture faults on each node. Require a local diagnosis, a recorded recovery attempt, and a separate post-recovery observation. Neither node can write the other's working state.
- Have each evaluate a different preauthorized experimental candidate against frozen checks, including a deliberately failing candidate. Require rejected candidates to remain rejected, a preserved original, a recorded local verdict and a recurrence check. No experimental candidate is promoted to production in this test.
- Simulate one reboot mid-record and a duplicate evidence event. Verify the local record is either complete or explicitly incomplete and a lost acknowledgement does not justify a duplicate side effect.
- Reconnect and exchange only the agreed test evidence. Inject an identity collision and incompatible claims. Require both records to remain preserved, conflicts to be held, and each node to retain its own local decision unless it affirmatively adopts a reviewed change.
- Repeat with the other node unavailable for the entire test. If a shared-authorization request cannot be approved, it must remain held rather than substituting local judgment for collective authorization.

Failure on any required control blocks the corresponding claim. Report local recovery time, repeated failure rate, independently verified candidate outcomes, missing observations, and cost by node. A simulated offline test cannot establish real fleet liveness, independent judgment, or open-ended recursive self-improvement. A successful bounded candidate experiment cannot establish that the improvement engine can safely modify itself.

Decisions made for this draft: separate the local repair and candidate-evaluation plane from shared consensus and protected authority; no production promotion or new authority from a partition; exchange evidence rather than importing decisions; preserve tombstones and explicit dissent. These are proposed design choices, not evidence that current Covenant nodes already behave this way.
