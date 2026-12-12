# Stable brief: replay test, registered before the first timed request (2026-12-12, Claude)

Question: with Tetsu's real standing message (built on the laptop, never committed; only its hash and token count are recorded), does holding the brief still across a conversation cut what the model server re-reads and the time per turn, compared with the current behaviour, where the phone check-in line and the teacher's queue line change between turns?

Setup: an isolated llama-server on 127.0.0.1:8095 with the keeper's flags (the serving Q4_K_M, -c 8192, -np 1, -t 5, --cache-ram 256), temperature 0, seed 545, 48 output tokens. Production keeper untouched. One conversation is eight turns of fixed, neutral questions (questions.json), with each reply the model's own answer fed back as history.
- FRESH (current): before each turn, the brief's teacher's-queue count goes up by one and its phone check-in minute moves forward by one; nothing else changes.
- HELD (proposed): the brief is identical on all eight turns.
Each conversation starts a new server process. Four repetitions, order FRESH-HELD, HELD-FRESH, FRESH-HELD, HELD-FRESH. No reruns; every attempted row is kept.

Primary: prompt tokens the server evaluated (re-read) on turns 2-8, summed per conversation, and wall time per conversation, both paired by repetition.
Decision rule, fixed now: HELD qualifies to go to Tetsu's door (after his answer under covenant #92) only if its evaluated tokens on turns 2-8 are lower than FRESH in 4 of 4 repetitions, its wall time is lower in at least 3 of 4, and no turn fails (HTTP error, timeout, empty reply). Answers are reported (byte-identical turns counted), not graded: the two conditions differ in the brief's numbers, so their replies may differ.
Not covered: the 161 re-reads that come from the conversation history sliding forward; the 109 full misses; any effect on answer quality of a brief up to 30 minutes old.
