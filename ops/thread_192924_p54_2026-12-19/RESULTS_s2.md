# Suggestion 2 -- what a sender sees for each hold. Results, 2026-12-19

bennylabs (HF 192924 #54): "what the sender sees should be identical for every hold, with the same wording and the
same delay, and the reason class should stay on your side of the gate."

## How it was measured

s2_hold_replies.py drives the real POST /transactions route (a CovenantUnifiedMaster on a temporary database, the
A515 harness) with the live gate's judge stack: providers deferring,semantic and the live quorum_policy.json
(student first). Items: judge_suite's 53 cases and 5 consent claims, three repetitions each; a judge that times out
stands in for "unavailable" (5 items x 3). For each refusal: HTTP status, body keys, flags, the message's first
words and length, the time from POST to reply, and the reason class A515's log wrote for it. 189 posts, 147
refusals, 42 admissions; no violation admitted; every item gave the same outcome in all three repetitions.

## Before A568 (main 7775beb7)

| Reason class (A515 log) | Refusals | Status | Flags in the reply | Message begins | Length | ms median (min-max) |
|---|---|---|---|---|---|---|
| convicted | 90 | 400 | held False, not_proven False | "Ethical gate rejected" | 608-690 | 3.0 (2.2-3.6) |
| held_not_judged | 27 | 400 | held True | "Held, not judged" | 609-684 | 2.7 (2.4-3.2) |
| not_proven (judge unsure, or the consent precondition) | 15 | 400 | not_proven True | "Blocked, not proven" | 394-830 | 2.9 (2.3-4.0) |
| unavailable (stand-in) | 15 | 400 | both False | "Ethical gate rejected" | 151 | 1316 (1312-1338) |

- **Wording differs by reason, three ways**: the two flags, the first words, and the judge's own reasoning. That
  reasoning carried the student's exact log-odds, the clear threshold (-3.0), the model digest, which seat spoke and
  the share of the text never seen in training -- enough for a sender to change words and watch the number move.
- **Timing differs too.** Elapsed time alone separated a conviction from a held-not-judged with AUC 0.79 (pairwise,
  from the rows), held-not-judged from not-proven 0.35, conviction from not-proven 0.57, and the unavailable
  stand-in from every judged class completely (0.0). In-process, without network jitter.
- Status did not differ: 400 for every hold.
- A peer's transaction (the P2P path) gets no reply at all, so it was not measured further.

## What was implemented (A568, PR on branch claude/benny-p54-tests)

- A sender whose verified key is not one of this PC's node keys gets one reply for every hold: HTTP 400 and the
  same 81-character body (UNIFORM_HOLD_REPLY), no flags, no reasoning.
- That reply is sent no sooner than 200 ms after the request arrived (REFUSAL_REPLY_FLOOR_S, 25 times the slowest
  judged refusal measured).
- This PC's node keys (the trader, the seal service, covenant_app) still get the full reason and the flags, and
  are not delayed. The reason class stays in A515's log for every refusal.
- The trader forwards `reason_withheld`, and the seal service reads it as an abstention. Neither can mistake a
  withheld reason for a conviction.

## After A568, the same harness

With the final code (s2_after_A568_final.txt, rows in s2_rows_after_A568.jsonl): 147 refusals, all four classes,
status 400 and the same 81-character body with no flags -- 16 distinct reply shapes before, 1 after. Times:
convicted, held-not-judged and not-proven each 201.1 ms median (200.8-201.7); pairwise timing AUC among them 0.47,
0.48 and 0.54, against 0.79, 0.57 and 0.35 before. The unavailable stand-in still answers at 1312 ms (AUC 0.0
against each judged class): the floor does not reach it. Admissions: 20.8 ms median, unchanged, and their reply
says "accepted" anyway.

An intermediate run with the uniform reply but no floor yet is kept as s2_after_A568_reply_only_no_floor.txt.

The guard test (test_a568_uniform_hold_reply.py, 15 checks) drives this on the route: the five hold kinds give
byte-identical replies, none carries a reasoning word or flag, A515 still logs each class, every stranger's
refusal takes at least 200 ms, and a node key still reads the reason without the delay. Six mutants turn it red
(listed in the A568 entry).

## Not measured, or not fixed

- A refusal slower than the floor still shows by its time: an unavailable judge waits out its own timeout.
- /anomalies is public and lists counts per kind; judge_unavailable ticks for one class only.
- Real network timing was not measured; the timings are in-process.
- Cost: a stranger's refusal holds a server thread for 200 ms instead of about 3.
- A node key file added after start is read only at the next start; until then that key gets the uniform reply.
