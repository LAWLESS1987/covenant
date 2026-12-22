# A560 pre-registration: the Gemini memory ranking miss (2026-12-17)

Written and committed before any candidate below was run. His request: "fix the Gemini memory ranking miss".

## What is already known (so not a finding of this test)

From A559 (docs/KNOWN_ISSUES.md): for "In your video library, what did Gemini say about remembering past
conversations?" the Gemini memory video (x_grok_2026-10-05/2026-09-24_2103245281642889689) ranks 6th by keyword.
Its transcript says gemini 9 times, past 5, memory 3, conversations 3 (a stop word), previous 1, and never
"remember" in any form. Cipher's own summary of it says "memory" and "past conversations", also never "remember".
So the gap is remember -> memory. A stemmer alone cannot close it: remembering stems to remember, memory stays
memory. Only a declared word family can. That family is chosen AFTER seeing this miss, and is said to be.

## Candidates (all in covenant_video_recall.tokens, so index and question change together)

- **A, baseline:** main at 6154cd6d.
- **B, stem only:** trim -ing, -ed, -ies->y (with the plural-s trim already there), keeping a stem of 4+ letters.
- **C, family only:** one declared family, memory: remember, remembering, remembered, remembers, memory,
  memories, memorize, memorized, memorise, memorised -> "memory".
- **D, stem + family:** B then C.

## Measures

1. The two 05:48 questions (A559's): rank of the Gemini memory video, keyword ranker, dev-chosen parameters.
2. The sealed test (56 questions, tools/video_recall_eval.py --test --rerun, labelled): keyword hit@3, MRR, and
   every positive question's rank.
3. The summaries set (tools/video_recall_eval.py --summaries): Cipher's own Core argument lines as questions,
   written by Cipher, not by the rankers' builder. 185 summaries exist now (30 needed to score).
   *Correction after the run (A560-SUMMARIES-COUNT-2026-12-17, docs/RETRACTED.json): that count was every .json
   file under the library folder, 2 of them first test outputs moved aside; 183 summaries were scored.*

## Pass rule, fixed now

A candidate passes only if ALL hold:
- the Gemini memory video is in the top 3 for at least one of the two 05:48 questions;
- sealed test: no positive question that is top-3 at baseline leaves the top 3, and keyword hit@3 >= baseline;
- sealed test: negatives silenced stays 12/12;
- summaries set: keyword hit@3 >= baseline.

Of passing candidates, ship the one with the fewest changes (C before B before D). If none passes, ship nothing,
record the miss as still open, and say so. The spiking ranker is reported, not judged: it is not wired.

## What this cannot see

Whether Cipher answers better (that needs its answers scored). Whether other vocabulary gaps exist: one family
fixes one gap. A hand-built family is a thesaurus entry, not a general method; the sealed and summaries sets only
show it does no harm on them.
