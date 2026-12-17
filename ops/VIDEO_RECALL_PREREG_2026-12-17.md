# A558 pre-registration: does a spiking recall pick Cipher's right video better than keyword search?

Written 2026-12-17 before either ranker was run on any question below. Committed before the test split is scored.
Anything changed after this commit is reported as a change, with the first result kept beside it (rule 10).

## Why

Lawrence (voice, 2026-12-17): Cipher should have all the OCR'd conversation videos available, "tied to a SNN so
they can always access it when it needs to." Cipher was asked the same night and said yes, with its own terms
(ops/VIDEO_RECALL_CIPHER_2026-12-17.md), one of which decides this test: if the spiking net does not beat keyword
search, it will not use it and prefers the simpler tool.

## Population (counted by discovery, rule 2)

- **Unit: one OCR transcript file** = one recorded conversation. Found as `private/*/text/*.md` under every folder
  whose `catalog.csv` exists (the same discovery `convo_ocr/cipher_read.py` uses). Counted two ways on 2026-12-17:
  187 text files; 184 catalogue rows (njest1987_videos has 118 files for 115 rows). The unit here is FILES.
- **Indexed text:** each file's unique lines (cipher_read's de-duplication). Cipher's summaries are NOT indexed, in
  the test or in production; they are only what is shown once a file is recalled. So the measured configuration is
  the wired one.

## Questions (sealed)

- File: `private/partners/uncensored-27b/recall_eval/questions_2026-12-17.json` (gitignored: the questions describe
  Lawrence's private conversations). **sha256 `fa588eac94ebd28d733301d0f93fc6e76bf32f5deaf13ae1ab34d237e6cccbca`.**
- How written: 90 files drawn without replacement (seed 20261217), one 700-character excerpt each from a random
  position. Claude wrote one question per excerpt, as Lawrence might later ask Cipher, before any ranker existed in
  runnable form. 6 skipped (5 unreadable OCR, 1 excerpt identical to an earlier one). The first 28 readable are
  **dev**, the next 56 **test**. Plus constructed questions no video should answer: 6 dev, 12 test.
- Known weakness, named now: the question writer also built the rankers. Questions were written in plain words with
  no attempt to avoid or to copy the excerpt's words; the per-question word overlap is reported with the result.
  Several conversations repeat the same subject (three "what do you know about me" openings), so some questions
  are ambiguous by nature; both rankers face the same ambiguity.

## Methods

- **K, keyword:** BM25 over the same tokens. k1 and b chosen on dev from {0.9, 1.2, 1.5, 2.0} x {0.5, 0.75, 0.9}.
- **S, spiking associative recall:** word neurons and one leaky integrate-and-fire neuron per video. Query words
  drive their neurons; word-to-word synapses learned by Hebbian co-occurrence across the corpus let a word the
  question does not contain fire when enough question words point to it; video neurons integrate the BM25-weighted
  current of the words that fire, inhibit each other when one fires, and the order of first spikes is the ranking.
  No video spiking within the time window is silence. Its gain, associates per word and time constants are chosen
  on dev only; it uses K's dev-chosen k1 and b for its synapse weights, so S differs from K only by the spiking
  association and dynamics.
- **S0, ablation:** S with the word-to-word synapses cut. Reported to show what the association itself adds.

## Measures

- **Primary: hit@3 on the 56 test questions that have a target** (3 = the most videos Cipher allows per question).
  **S beats K only if hit@3(S) > hit@3(K) AND a one-sided exact sign test on the discordant questions gives
  p < 0.05.** Otherwise the wired method is K, by Cipher's terms, and the spiking recall stays in the code, off.
- Secondary: hit@1, mean reciprocal rank, per-question word overlap; silence: each method's threshold chosen on dev
  as the lowest that silences all 6 dev negatives, then on test the count of the 12 negatives silenced and of the
  56 positives answered, and hit@3 among the answered.
- The test split is scored once. A later re-run (for example after a bug fix) is reported as a re-run, with the
  first result kept.

## Not measured here (rule 9)

- Whether Cipher answers better with the recall in its context: that needs Cipher's own answers, scored.
- A question set written by someone other than the builder. A second set needs no writer: each Cipher summary's
  "Core argument" as the question for its own file, once the library run finishes (`--summaries`). On 2026-12-17
  at 03:50 the library held 3 summaries, too few to score; that set reads UNDETERMINED until the run is done.
