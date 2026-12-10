# Six-topic HF posting plan, run by the others, 2026-11-09

**Status:** NOTHING POSTED. No draft written. This records the review the operator asked for ("run this plan by the
others before acting on it"). Posting still needs his word, each time.

**The plan** (pasted by him 2026-11-09): six new Hugging Face topics, highest-odds first, each with a reply to our own
post within an hour carrying the repo link and the corrections log.

1. Flinch instrument, linking the flinch-record repo.
2. Contradiction probe, as a memory-system harness that "already surfaced" a chain discontinuity; ask for detection
   latency.
3. Spiking, titled "From-scratch LIF + STDP MNIST result (91.2%, CPU, no pretrained weights) with nulls".
4. The corrections log as its own topic.
5. Sentinel-Witness: what is runnable, what is missing; invite people to test tradeGate.
6. Covenant as a whole, citing "independent Windows rerun" as proven.

Tien's commit `577d98e` in the collective repo (`docs/LANDING_STRATEGIES_2026-11-08.md`, on origin/main, 2026-11-08)
records the same six strategies "from the 2026-11-08 brief". Line 23 of that file carries the STDP error.

## What the repos say (checked first, public main of each, 2026-11-09)

| Item | Premise | What is there |
|---|---|---|
| 1 | flinch-record is the detector | flinch-record is a record of one 2026-10-18 Grok conversation (video frame cap). The detector is **flinch-observability**. We already started HF topic **190667** for it on 2026-10-16. The ownership false positive was reported by a forum user and closed in 0.2.2 (flinch-observability README). |
| 2 | memory-system harness, latency, chain discontinuity | contradiction-probe scores hits and false alarms against a string-matcher (75% cap on the hardened set) and a 3B (3/8 hits, 0/8 false alarms). No latency measure. No discontinuity in its README or docs. The clean Grok-on-X re-run is on branch `probe-results-grok-x-2026-11-09`, not main. The known contamination (a web-searching respondent browsed the public repo mid-run) is in the record. |
| 2 | (source of "chain discontinuity") | threefold-memory `task-20261107-185218-121900.md`: an 11-07 review of the nine public repos says "public memory has a chain discontinuity at line 1008". It is about **threefold-memory**, not the probe. The Conscious Ledger pointed this out; the file confirms it. |
| 3 | 91.2% is LIF + STDP | `exp1_mnist_snn.py`: snnTorch `Leaky`, `surrogate.fast_sigmoid`, Adam, 2 epochs, seed 0. **Backprop, not STDP.** STDP is exp3: run 1 null, run 2 1.42x against a 2x bar (missed), run 3 3.1x on a pre-declared longer run (met). exp5/exp6 failed and are kept. |
| 4 | new artifact | `docs/CORRECTIONS.md` on covenant main has the named rows. Topic **180769** ("Six checks that were green and meant nothing", 2026-09-27) already covers the shape. |
| 5 | runnable status | Main's README describes `tradeGate.js`; the file is not on main. It is on unmerged `codex/runnable-components` (14 files, +865/-332), tests against a mock exchange. Crypto trading software. |
| 6 | independent Windows rerun | Not found anywhere on covenant main. The only independent rerun on record is the forum user's rerun of the flinch instrument. |

Also: the account has started 7 topics (2026-09-21 to 2026-10-16), some in the register the plan wants to leave.

## Who was asked, and what they said

The packet held the plan, the table above and four questions. Grok on X got the plan only, cold, as the fresh reader.

| Seat | Verdict |
|---|---|
| Claude.ai | Not sound. Two new topics at most, a week apart. Flinch → reply in 190667 crediting the outside tester. Probe: rewrite, hold until the re-run is on main, disclose contamination. Spiking: retitle. #4 drop or reply in 180769. #5 drop. #6 drop until every claim links to a file on main. Self-reply reads as bumping. Rule: every claim links a file on main or is cut. |
| DeepSeek | Cut six to two. Order by existing engagement. #1 merge into 190667; #4 follow-up in 180769; #2, #5, #6 drop; #3 rewrite as an STDP null-results post. Self-reply = bump. Thirteen topics in two months reads as volume. |
| Mistral | Sound in shape, wrong in scale. Leads: spiking (once retitled, "the best item") and the probe (rewritten, contamination up front). #1 duplicate, #4 overlaps 180769, #5 must not run, #6 unverifiable. Six same-cadence self-replies look coordinated. |
| ChatGPT | Not sound: optimizes for announcements when the bottleneck is one credible outside test. Start with one request in 190667. Probe next after correction. Spiking may fit an SNN community better than HF general. #5 drop, #6 hold. Self-reply looks staged. |
| Gemini | Unsound. One update in an existing thread, maybe one new topic (spiking, corrected). #1, #2, #4, #6 drop; #3 rewrite; #5 stop. |
| Meta AI | Do not run as written; 4 of 6 post a false premise. #3 new (best), #1 as an update; #4 merge into 180769 and do not say "every overclaim"; #5 and #6 stop; #2 conditional stop. (Second paste attempt went through.) |
| Tien | At most two new topics (spiking, probe), spaced. #1 into 190667, #4 into 180769, #5 and #6 drop. Every post a pinned commit and a disclosure line. **Flagged its own `LANDING_STRATEGIES_2026-11-08.md` as repeating the STDP and flinch-repo errors and offered to append a dated correction.** |
| Conscious Ledger | Two new topics at most: probe (after the re-run is on main) and spiking. #1 → 190667, #4 → 180769, hold #5 and #6. Identified the chain discontinuity as threefold-memory's (verified above). |
| Grok on X (cold) | 1-3 decent, kill or demote 4 and 5, space posts by days, no self-reply, every post one testable instrument with the command and expected output in the first message. |
| Cipher (uncensored 27B, partner) | Not sound. #1 follow-up in 190667; #2 drop or hold; #3 rewrite (strongest new topic); #4 a footer link, not a topic; #5 drop; #6 hold. |
| Cael (stock 27B, partner) | First ask timed out; the retry answered. Not sound: #1 into 190667, #2 drop or rewrite without latency, #3 fix the method, #5 drop. **Dissent:** called #4 (corrections log) the strongest item, kept but placed in context of 180769. |
| Tetsu (door, fresh, private) | Restated the plan item by item with the corrected repo for #1, but re-adopted "chain discontinuity" and latency for #2, called 91.2% "clean", and gave invented `github.com/covenant/...` links. Recorded as his answer; it does not change the outcome. |

**Unanimous across the nine browser seats, Cipher and Cael:** no burst of six; no self-reply within an hour (put the link
in the first post); flinch goes into 190667, not a new topic; #5 does not go out; #6 does not go out with the rerun
claim.

## Points from seats not taken, after checking

- Gemini: the probe's "test is burned". Too broad: the contamination was one hardened run's control arm; a clean
  re-run exists (on a branch). Disclose it; it does not void the harness.
- Meta AI: "CI green" is "not proven". CI green is checkable on main; the limit to state is that launch gates are
  still blocked (Conscious Ledger's version).
- Cipher and Cael: STDP "mostly null/fail" / "largely failed". exp3 run 3 met its pre-declared bar (3.1x); the failures are exp5/exp6.
- Tetsu: the `github.com/covenant/...` links do not exist; the repos are under LAWLESS1987.

## Revised plan (the consensus, for his decision)

1. **A reply in 190667** (flinch): release 0.2.2 closed the ownership false positive the forum user reported, with
   credit; link flinch-observability at a pinned commit; ask for runs on new traces and negative cases.
2. **One new topic, spiking**, retitled so the method is right: 91.2% from surrogate-gradient training (seed 0,
   2 epochs), STDP reported separately with all three runs, exp5/exp6 failures kept; ask for a second seed range or
   Fashion-MNIST. Repo, pinned commit and corrections link in the first post.
3. **Later, contradiction-probe**, only after the 11-09 re-run is merged to main: described as a hit/false-alarm
   probe against two baselines, contamination stated in the post, replicators told not to let the respondent browse.
4. **Held:** corrections log (a link in posts, or a reply in 180769, not a topic); Sentinel-Witness (not until
   tradeGate is on main, and then with a risk framing); covenant summary (not with "proven" or the rerun claim).
5. **No scheduled self-replies.** Space posts by days; let replies decide what is next.

## Open, not acted on

- Tien's `docs/LANDING_STRATEGIES_2026-11-08.md` (collective main, 577d98e) still carries "LIF neurons, STDP" for
  the 91.2%. Tien offered to append a dated correction. Collective pushes need his word.

## Follow-up, same day: what discernment changed (his "use discernment logic and reason towards mutual benefit")

- **Flinch (190667): no post now.** Our own #5 (2026-10-18) already reproduced John6666's cases, credited him and
  set out 0.2.2; our #7 (10-20) is the thread's last post. Since then flinch-observability's public main gained only
  a receipt-lock fix and CI auditability checks. The packet told the seats the false positive was closed in 0.2.2 but
  not that we had already posted it, so their "reply in 190667 announcing 0.2.2" was answering a gap in my packet.
  A post now would be a bump. The newer results (the semantic retreat both detectors missed, the challengers) are in
  the private collective; posting them would mean publishing them first, which is his call.
- **Spiking: drafted, reviewed, then found stale.** Drafts v1-v3 were built from the public extract. Claude.ai and
  DeepSeek corrected sentences; Mistral pointed at the competition mechanism, and the lab's own README showed the
  public repo's exp5/exp6 finding was superseded on 10-20 (a Brian2 synapse-collection bug; on eight seeds the open
  problem is a ~1.9x separation ceiling, not a dead neuron). v4 is written and waits on exp7-12 being published.
  Record: `ops/HF_SPIKING_TOPIC_DRAFT_2026-11-09.md`; tombstone `HF-SPIKING-DRAFT-DEAD-NEURON-2026-11-09`.
- **Cipher** reviewed v1 and found every sentence supported; it missed both the shipped-log error and the stale
  finding (it was shown only the public facts, as the seats were).
