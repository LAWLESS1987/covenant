# A562 pre-registration: the "Quick check" phrasing miss (2026-12-17)

Written and committed before any candidate below was run. His request: "Fix the Quick check phrasing miss".

## What is already known

On main at ceb27d58, "Quick check, one or two sentences: In your video library, what did Gemini say about
remembering past conversations?" has question tokens check, two, gemini, memory, past. The Gemini memory video
(x_grok_2026-10-05/2026-09-24_2103245281642889689) ranks 5th by keyword and is not shown. "check" is in 98
transcripts and "two" in 78. Here they shape the answer and are not about the conversation. Each also appears in
exactly 1 of the sealed questions, so the sealed test can show harm from dropping them.

## Candidates

- **A, baseline:** main at ceb27d58.
- **B:** FRAMING += {check, two}, dropped from every question.
- **C:** FRAMING += {check}.
- **D:** FRAMING += {two}.
- **E, phrase-level:** before tokenizing a QUESTION, remove only these asking phrases (case-insensitive): "quick
  check", "one or two sentences" / "one or two sentence", and "(in) one / two / three / a few sentence(s)".
  "check" and "two" stay content everywhere else. The index is unchanged.

## Measures

1. The Quick check phrasing: rank of the Gemini memory video, and whether `recall()` at Cipher's 1,150-character
   budget shows it.
2. The plain phrasing (no "Quick check" prefix): rank of that video (1st at baseline).
3. Sealed test, 56 questions: keyword hit@3, MRR, every positive question's rank, negatives silenced.
4. Summaries set (Cipher's own Core argument lines, 183+ questions): keyword hit@3.

## Pass rule, fixed now

A candidate passes only if ALL hold:
- the Quick check phrasing ranks the video top 3, and `recall()` shows it;
- the plain phrasing still ranks it 1st;
- sealed test: no positive question that is top-3 at baseline leaves the top 3; keyword hit@3 >= baseline;
  negatives silenced stays 12/12;
- summaries set: keyword hit@3 >= baseline.

Of passing candidates, ship in this order of preference, decided now: E (it touches only the asking phrases), then
C, D, B. If none passes, ship nothing and say so.

## What this cannot see

Other asking frames Cipher may be given. Whether Cipher answers better. Questions with a real "check" or "two"
outside the one sealed question that holds each.
