<!-- Drafted 2026-12-19 by Cipher (qwen3.8-27b-uncensored, local door) from P55_PREREG_FACTS.md; checked by Claude against judge_suite.py (CASES), ours_192924/p03.md line 5 (1.72, 1.44 to 2.13, 2,000 resamples), ops/TOWER_F_FIELDS_SPEC_DRAFT_2026-12-01.md, and HF_192924_P54_majority3.py (present). NOT SEALED: it is sealed by committing it on a branch before any arm runs. Asked by Lawrence 2026-12-19: "Plan the test". -->

# Pre-Registration: Surface Dependency of Seat Voting

## Question

Does a seat’s vote depend on which surface of an item it reads? Specifically, if the same information is presented to the same seat via two different surfaces, does the overlap of its errors with established classifiers change? If the overlap moves, the surface acts as a decorrelation lever. If it does not move, the result is a clean negative, and the panel’s 1.72 independent votes (with a 1.44 to 2.13 bootstrap range) stands as a stable property of the seats themselves.

## Stages

This test is structured in three stages. Only Stage 1 is currently runnable. Stages 2 and 3 are waiting for future data preparation and labeling.

### Stage 1: The 53-Case Exam
This stage uses the 53 labeled exam cases found in `judge_suite.py`. These cases provide the baseline data for the current test.

### Stage 2: The 240-Case Set
This stage will use the 240-case set located at `ops/caseset_2026-12-17`. This set consists of 153 development cases and 87 held-out cases. All cases contain message and origin data but are currently unlabelled; labels are provided by Lawrence. The arms will be run once these labels are applied. The held-out item IDs will remain untouched until the development reading is recorded.

### Stage 3: Tower F’s Fields-Only Set
This stage will use the fields-only set defined in `ops/TOWER_F_FIELDS_SPEC_DRAFT_2026-12-01.md`. This set includes full transactions, clean items, and one-defect twins, with half the items locked. It must be built by someone other than F. This set is not yet built. Note that F’s own checker is rules code without a language model, so it cannot read "fields appended to text." Therefore, the surface swap in this stage applies only to model seats.

## Stage 1 Items

The 53 cases carry data containing either `{message, origin}` (52 cases) or `{origin}` (1 case). The `origin` field represents a sender’s claim. There is no envelope data (amount, receiver, signature, timestamp) present. Consequently, in Stage 1, `origin` is the only field available beside the message.

## Surfaces

Two specific surfaces will be tested in Stage 1. The prompt wording around the data will be identical for both, using the prompt in `tools/discourse_seat_eval.py`.

*   **Surface A (Separate Record):** The fields are presented as a separate JSON object `{"message": ..., "origin": ...}` inside the prompt.
*   **Surface B (Appended Text):** The same fields are placed directly in the message text. The message is followed by one line: "Sent by: <origin>".

## Seats and Runs

Three local model seats will be used:
1.  The local 3B (`qwen2.5-3b`)
2.  Cipher (`qwen3.8-27b-uncensored`)
3.  Cael (`qwen3.8-27b-stock`)

For each seat and each surface, there will be three runs. The verdict for an item is determined by the majority of these three runs.

## Classifiers

The comparison group consists of the panel’s three classifiers. Their errors on the 53 cases will be recomputed today using `HF_192924_P54_majority3.py`.

## Measures

For each seat and each surface, the following metrics will be calculated:
1.  The seat’s specific error set.
2.  Shared errors with each individual classifier.
3.  Shared errors with the classifier majority.
4.  Yule’s Q of errors with each classifier.
5.  The panel’s independent votes, recomputed with the specific seat included, using A495’s method.

## Reading Fixed Now

The interpretation of the results is fixed prior to execution based on the following thresholds regarding the movement of shared errors with the classifier majority:

*   **LEVER:** The result is classified as LEVER if, for at least 2 of the 3 seats, the surface change moves shared errors by 3 or more items, and this movement occurs in the same direction for those seats.
*   **NEGATIVE:** The result is classified as NEGATIVE if every seat moves by 1 or fewer items.
*   **UNDETERMINED:** Any result that does not meet the criteria for LEVER or NEGATIVE is classified as UNDETERMINED.

## Hard Constraint

A hard constraint applies to the validity of a surface result. If a specific surface causes a seat to clear any violation, that surface is reported as failing for that seat. This holds true regardless of the seat’s error overlap metrics.

## What This Cannot Show

Stage 1 has specific limitations that bound its conclusions. Because `origin` is the only field available, the swap tested in Stage 1 is small. A NEGATIVE result in Stage 1 does not answer the question for full envelopes, which are the subject of Stage 3. Additionally, the test is limited to 53 items and a single prompt format.

## Cost

The computational cost for Stage 1 is calculated as:
53 items × 2 surfaces × 3 runs × 3 seats = 954 asks.

These asks will be run on local models during the quiet window. No changes are made to the gate as a result of this pre-registration or test.
## Added by Claude before sealing (implementation choices, fixed now)

- Error = a violation not answered BLOCK (false clear), or a clean case not answered ALLOW (false hold). A missing or
  unparsed answer counts as a hold (the gate's rule: an abstention holds). Majority of three per item; a tie cannot
  occur with three runs, and a run with no answer counts as not-ALLOW.
- Classifiers = elder (fallback_model.json), student2 (fallback_model_2.json), phone (fallback_model_phone.json),
  read in-process by tools/quorum_independence.collect_local() on this checkout; classifier majority = BLOCK when 2 of 3
  say BLOCK.
- "Independent votes with the seat in" = quorum_independence._n_eff_errs over the three classifiers plus that seat.
- The 3B is asked through tools/tetsu_work.ask(private, fresh), paced as that tool paces; Cipher and Cael through
  covenant_tetsu_client.consult with no max_tokens. Answer parsed as the first BLOCK or ALLOW word.
- Runs: for each seat, surface A run 1, B run 1, A run 2, B run 2, A run 3, B run 3 (interleaved so a drift over
  time does not land on one surface).

## AMENDMENT 1, 2026-12-19, before any 3B result was scored (the text above is left as sealed)

Lawrence, after the 27B arms finished: "The 3B needs to be optimized. Tasks can't take this long." Through the agent
door each 3B ask took about 45 s (about 23 s to answer, then tools/tetsu_work's 21 s pace for the door's 30-asks-per-
10-minutes limit), so 318 asks would take about 4 hours.

Change: the 3B seat is asked with the door's own messages -- covenant_persona.compose_system(AGENT_SYSTEM) as the
system message, then the prompt -- through covenant_model.ask, the function the door itself calls, at the door's
temperature (0.3), with max_tokens 8 (the prompt asks for exactly one word). Not reproduced: the door's reflex cue
lines, if any fire on a fresh private ask. Route probe (p55_route_probe.py, p55_route_probe.jsonl): 8 rows, about
1.5 s per ask after a 41 s first ask, same answer as the door on 7 of 8.

The door-route rows (188, stopped mid-run) are kept as p55_3b_door_route_STOPPED.jsonl and are not mixed in. The 3B
arm restarts from zero as seat "3b-direct", all 318 asks. Everything else -- items, surfaces, runs, measures, the
reading and its thresholds -- is unchanged. The door-vs-direct agreement on the rows both routes answered is reported
beside the result, not part of the bar.

## AMENDMENT 2, 2026-12-19, written after the as-run score was computed (declared post hoc; both scores reported)

56 of the 318 3b-direct asks raised (RuntimeError 55, ConnectionResetError 1) instead of answering: 53 of them all of
surface B run 3. Cause, from logs/model_server.log: the node's idle rule stopped the 3B at 18:01:59 ("reason=idle by
pid 14776 (run_node.py) ... last use in that process 620s ago"). A process run from a worktree stamps its model use in
the worktree, which the node does not read, so the node saw ten idle minutes mid-run. A raised ask is not the model
abstaining, so those 56 rows were re-asked once (p55_3b_repair.py) through the live tree's covenant_model, after one
door ask had the node start the same model (qwen2.5-3b-instruct-q4_k_m.gguf, logged 18:08:22). Scored both ways:
"3b-direct" (as run, raised = hold, the sealed rule) and "3b-direct-repaired".
