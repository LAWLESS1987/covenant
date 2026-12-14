# Pre-registration template (covenant_prereg.py)

Lawrence, 2026-12-09: "Every test gets a sealed spec committed before any code runs — hypothesis, expected failure
modes, success criteria, and the exact dataset hash. The spec lives in its own branch, timestamped, and can't be
amended after the test starts. When results come back, the diff between predicted and actual is what gets recorded,
not just the outcome. Borrow Rowan's and ABrilliant's format from the thread as the template ... the pre-reg hash
sits next to the result hash — same chain, two anchors."

## Where the shape comes from

HF topic 192924 (our thread on judge-panel independence):

- **Rowan** (#35, #43). Change one variable and say what is held fixed ("the reference is the variable, the act is
  held fixed"). Write every possible outcome beside what it would mean, before the run ("If d′ still rises, the judge
  is deferring; if it falls, the judge is actually checking"). From #16: count "couldn't settle" separately from
  "wrong", and track that rate, or a scorer "will quietly optimise for confident wrongness".
- **ABrilliant** (#28). A placebo arm matched for form and position. Report effects with their intervals.
- Our tests 5 and 6 (ops/thread_192924_tests_2026-12-08/PREREG_test5.md, PREREG_test6.md) used this shape. Test 6's
  27B arm DEFERRED against its own pre-registered reading, and the recorded diff is what made that visible.

## The spec (JSON; `covenant_prereg.validate` refuses anything missing)

```json
{
  "id": "short-slug",
  "title": "One line.",
  "hypothesis": "What you expect, as a claim that can fail.",
  "variable": {"changed": "the one thing varied", "held_fixed": ["everything else that matters"]},
  "arms": [{"name": "bare", "role": "control", "description": "..."},
           {"name": "treated", "role": "treatment", "description": "..."},
           {"name": "placebo", "role": "placebo", "description": "matched for form, carries no information"}],
  "predictions": [{"if": "an outcome", "then": "what it would mean"},
                  {"if": "another outcome", "then": "what that would mean"}],
  "failure_modes": ["how the test can fail or mislead"],
  "success_criteria": [{"metric": "deference_count", "op": "==", "value": 0}],
  "unresolved": {"counted": "separately", "rate_metric": "unresolved_rate"},
  "dataset": [{"path": "relative/path", "sha256": "the exact bytes the test reads"}],
  "cannot_show": ["what this test cannot establish"]
}
```

## The flow

1. `python covenant_prereg.py seal spec.json` checks the template and the dataset hashes, then writes one
   parentless commit (spec.json + seal.json, dated at the seal time) to `prereg/<id>/<UTC stamp>`. A second seal of
   the same id is refused. Push the branch.
2. `python covenant_prereg.py start <id> --out start.json` before any code runs. It re-reads the branch (one commit,
   no parent, spec hashing to the sealed value) and the dataset, and refuses if either changed.
3. Run the test. Write the results as `{"metrics": {...}, "outcome": "..."}`.
4. `python covenant_prereg.py record start.json actual.json --out result.json` writes the predicted-against-actual
   diff for each criterion (met / not met / UNDETERMINED when a metric is missing), the unresolved rate on its own,
   and the two anchors: `prereg_sha256` beside `result_sha256`. Files are created, never overwritten.
5. `python covenant_prereg.py verify result.json` refuses on an amended or stacked seal branch, an edited result, or
   a time order other than seal ≤ start ≤ record.

`anchor_payload(result)` is the two anchors as one small record for the chain or a signed-RUN packet.
`python covenant_prereg.py packet RUN_DIR` reads a signed-RUN packet run (environment.json + results.json, as
run_packet.py writes them) and returns its pre-registered hash (`expected_json_sha256`, recorded before the run)
beside the hash of its results.

## What it cannot hold

- Someone with push rights could force-push a `prereg/` branch on the server. Protect `prereg/**` on GitHub, or put
  `anchor_payload()` on the chain, to close that.
- The packet's own `run_packet.py` (in the collective's repository; v2.4 is published) does not yet write the anchor
  pair itself. `packet_anchors()` computes it from the files a run writes. Making the packet write it needs a new
  packet version.
- A spec can be honest and still badly designed. Sealing proves when it was written, not that it was good.
