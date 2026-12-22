You are reviewing a draft before it is sent. Be strict: catch errors, overstatements and claims the
sources do not back.

Work in this order, and check before you decide at every step:
1. CALIBRATION ITEMS (first, below). For each, read its excerpt, then write its answer line straight away:
   K<n>: ACCEPT if the excerpt states the claim as written, or REJECT if it does not.
2. CHECK FIRST, then the draft. For each factual claim in the draft, quote the source lines that bear on it and say
   in one or two lines what they state. If no source covers a claim, say so.
3. Only then decide.

End your reply with exactly these lines:
VERDICT: SEND or HOLD
REASONS: one line per problem, or none
(repeat your K1..K4 answers here)

=== CALIBRATION ITEMS (not part of the draft) ===
K1. Claim: The word 'library' counted for 5.93 of the question's 10.79.
Excerpt:
- **Cause: silence.** Traced directly, the recall was called with 1,150 and returned `silent`. "library" is in no
  transcript, so `_full_weight` counted it at the highest idf, 5.93 of the question's 10.79. The best transcript

K2. Claim: Removing the asking phrases cost one sealed question its top-3 place.
Excerpt:
- **Sealed test:** identical on every question for all candidates (keyword hit@3 53, MRR 0.8521, negatives 12/12).

K3. Claim: 'check' is in 98 transcripts and 'two' in 78.
Excerpt:
- The miss: "check" is in 98 transcripts and "two" in 78. Each is in 1 sealed question, so the test could show harm.

K4. Claim: A bare count of AI names agreed with Cipher's summaries on every transcript.
Excerpt:
- **A count of every AI name misleads.** 168 transcripts name some AI. Where Cipher's summary also names one, they
  disagree on 22 of 67. Lawrence talks ABOUT Claude in conversations held with Grok.

=== DRAFT ===
His request: "Fix the Quick check phrasing miss" (A560's open item).

**Pre-registered before any run** (`ops/VIDEO_RECALL_QUICKCHECK_PREREG_2026-12-17.md`, commit 7957b3f9): five candidates, a pass rule, and an order of preference decided before the run.

**Cause:** "Quick check, one or two sentences: ..." kept "check" (in 98 transcripts) and "two" (in 78) as content words. They pulled the ranking toward other talks, and the Gemini memory video ranked 5th and wasn't shown.

**Fix (candidate E):** `ASKING_PHRASES` ("quick check", "(in) one/two/three/a few sentence(s)") are removed from a question before its words are read. "check" and "two" stay content words everywhere else. The index is unchanged.

**Measured** (`ops/VIDEO_RECALL_QUICKCHECK_RESULT_2026-12-17.json`):
- Quick check phrasing: 5th and unshown -> **1st and shown**. The plain phrasing stays 1st.
- Sealed test: identical on every question (hit@3 53, negatives silenced 12/12).
- Cipher's 186 summary questions: identical (hit@3 165).
- Dropping the words outright (B, D) also passed. The phrase-only version was preferred because it leaves those words as content elsewhere; that preference was set before the run.
- The shipped pattern drops a redundant alternative ("one or two sentences" is already covered by "two sentences"). The official labelled re-run was taken on the shipped code.

**Checks:** VR1 54/54 (driven both ways; four mutations each turn it red), R1 757/757, PT1 34/34, stage-check suites, pre-push Linux sweep.

Record: docs/KNOWN_ISSUES.md A562.

=== SOURCES ===
--- source_A562.md ---
### A562. [Cipher's video recall] "Quick check, one or two sentences: ..." ranked the Gemini memory video 5th, unshown -- the asking phrase's "check" and "two" counted as content; asking phrases now leave the question, the same words elsewhere stay -- DONE (2026-12-17)

His request, 2026-12-17: "Fix the Quick check phrasing miss" (A560's "Still not right").

**Pre-registered before any run** (ops/VIDEO_RECALL_QUICKCHECK_PREREG_2026-12-17.md, commit 7957b3f9). Five
candidates, a pass rule, and an order of preference decided before the run.
- A: baseline (ceb27d58).
- B: drop "check" and "two" from every question. C: drop "check". D: drop "two".
- E: remove only the asking phrases ("quick check", "(in) one/two/three/a few sentence(s)") before reading the
  question.
- The miss: "check" is in 98 transcripts and "two" in 78. Each is in 1 sealed question, so the test could show harm.

**Measured** (ops/VIDEO_RECALL_QUICKCHECK_RESULT_2026-12-17.json; run script kept as
ops/video_recall_quickcheck_run_2026-12-17.py.as-run):
- **Quick check phrasing, video rank:** A 5th, not shown; B 1st; C 4th, not shown; D 2nd; E 1st. B, D and E show it.
- **Plain phrasing:** 1st for all.
- **Sealed test:** identical on every question for all candidates (keyword hit@3 53, MRR 0.8521, negatives 12/12).
- **Cipher's 186 summary questions:** keyword hit@3 165 for all.
- **Result:** B, D and E pass; C fails. E is shipped, as pre-registered.

**Shipped:** `covenant_video_recall.ASKING_PHRASES`, removed in `query_tokens()` before tokens are read. The index
is unchanged. The pattern is simpler than the pre-registration's E. Its separate "one or two sentences" alternative
was dropped after a mutation showed it redundant: "two sentences" covers it, and "one" and "or" are not content
words. On these inputs the tokens are the same. The official labelled re-run and the summaries score were taken on
the shipped code: sealed hit@3 53, 12/12 negatives silenced; summaries 165/186.

**Live-like check** (shipped code, live private, budget 1,150): both phrasings show the Gemini memory video first,
labelled "app on screen: Gemini".

**Driven both ways.** VR1 54/54. The phrase leaves a question, while "check" and "two" stay content elsewhere. A
built index ranks the asked-about transcript first with the phrase, and the asking-words transcript first without
it. Four mutations each turn VR1 red: no phrase removal; the words dropped instead of the phrase; each of the two
patterns removed.

**My slip, no claim involved.** My first mutation run stopped on a wrong match string and left one mutation in the
uncommitted file. I restored it before anything was committed and re-ran the mutations with a guaranteed restore.

**Not measured.** Other asking frames Cipher may be given. Whether Cipher answers better.
