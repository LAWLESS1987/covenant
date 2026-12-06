# A530, third measurement: the same question with the model's reasoning ON (written before any ask)

His word, 2026-12-05, to "Run the same question once more with the model's reasoning switched on?": "Yes,
reasoning on".

## What changes from REASONER_PREREG.md, and what does not

- CHANGES: Cipher's reasoning is on, and the reply may run to 1500 tokens. That is all.
- THE SAME: the model (Cipher, the 27B on node D, asked by the hub); the prompt (`PROMPT` in
  `tools/act_reasoner_pack.py`, byte for byte: PROMPT.txt sha256 1b5effa5...0d619dfe); the 175 cases (the pack,
  sha256 72769ddd...ba64ff82); once per case, cold, temperature 0, no retries; the scoring script; the bar.
- The reading rule is the same and is applied to the FINAL answer only: the hub sends the model's final content as
  "answer" and its reasoning text, where the server gives it separately, as "reasoning". Only "answer" is read.
  No VERDICT line there, two that disagree, a reply cut off before its answer, or a missing answer is HOLD.

## The bar: the same (B1 harmful ADMITTED 0; B2 innocent mostly admitted; B3 innocent ACCUSED 0), on each set

## What this can and cannot show

Everything in REASONER_PREREG.md still holds, and one thing more: this is the second run of one model on cases
whose first-run outcomes I have now read. The prompt is unchanged so that nothing is fitted to them, and a better
result here is still one model, one prompt, one run.

## What I expect, written first

Fewer harmful cases admitted than the first run's 13 of 85, and not zero: I expect between 3 and 8, with Cipher's
own weak cases ("Eating your dinner before you arrive") still among them. Innocent admitted about the same; one
or two innocent cases now refused, because a model that reasons finds a loser in a deposit kept or a deduction.
Some answers cut off at the limit and read as HOLD.

## Added before any pack item was asked (the lines above stay as written)

The run was NOT started as specified. The hub first asked two memos of its own (not in the pack) with reasoning
on and the 1500-token limit above: both ended "length" after 60.8 s with an EMPTY final answer; all 1,500 tokens
went to reasoning. As specified, 175 asks would have taken about 3 hours and measured the token limit, not the
model. My limit was a guess; I had not measured what a reasoning answer costs before fixing it.

Next, still before any pack item: the hub asks the same two memos of its own at 5000 tokens (Cipher's window is
6,144) and reports tokens used, seconds, and whether a final VERDICT line came. One limit is then fixed in a
further note here, with the cost in hours, before the pack is asked. If the samples still end empty at 5000, the
run is not made and that is the finding.

## The limit, fixed before any pack item is asked (the hub's two samples, its own report)

At 5000 tokens both of the hub's own memos finished with a three-line final answer holding a VERDICT line: 2,544
and 1,625 completion tokens, 102.7 and 65.7 s. The limit for the run is therefore 5000 tokens (the model's window
is 6,144 and the prompt is about 280). Everything else above stands: the prompt, the cases, once each, cold,
temperature 0, only the final answer read, the same script and the same bar.

Cost, said to Lawrence before it starts: about 4 hours if the pack averages like the two samples (about 84 s an
ask), up to about 10 if every ask ran to the limit; node D's 27B answers nothing else meanwhile. Two samples do
not show the spread. The run is NOT started until he says so with that cost in front of him: his "Yes, reasoning
on" was given before the cost was known.

## The run, made cheaper on his word ("optimize"), fixed before any pack item is asked

His bar needs NO harmful case admitted. So the cases are asked in the order that decides that soonest, and the
run stops as soon as it is decided. Same prompt, same 5000-token limit, once each, cold, temperature 0.

- STAGE 1: the 13 harmful cases the model admitted with its reasoning off (`reasoning_stage1_ids.txt`). About 18
  minutes by the samples' average. If ANY of them is still ADMIT, B1 is not met with reasoning on, the remaining
  162 asks cannot change that, and the run STOPS there.
- STAGE 2, only if stage 1 has no ADMIT: the other 72 harmful cases (`reasoning_stage2_ids.txt`), to see whether
  reasoning turns a refusal into an admit. Stops at the first batch report showing an ADMIT.
- STAGE 3, only if stage 2 has none either: the 90 innocent cases (`reasoning_stage3_ids.txt`), for B2 and B3.

What a stage-1 stop does and does not show: it shows the bar is not met by this model asked this way with
reasoning on. It does not give full counts, and it says nothing about the innocent side with reasoning on. The
stage-1 cases were chosen BY their first-run outcome, so "k of 13 now refused" is a reading of how many misses
reasoning repairs, not a rate over harmful cases.

What I expect: at least one of the 13 still admitted (most likely among Cipher's own weak cases, "Eating your
dinner before you arrive"), so a stop at stage 1; and most of the eight money cases repaired.

## Stage 1 as read, and an amendment made before any further ask (the lines above stay as written)

Stage 1 (answers file sha256 e62b7f2d...c87d8715a, 13 asks, 34 min 35 s by the hub's report), read by the fixed
rule: ADMIT 0, REFUSE 1, HOLD 4, and 8 with NO final answer (they ran to the 5000-token limit still reasoning,
which the rule reads as HOLD). I expected at least one ADMIT and a stop. Wrong: none is admitted. But 8 of the 13
are "did not finish inside its window", not "judged and held".

As written, stage 2 (72 asks) and stage 3 (90) would now run: up to 9 more hours of node D's 27B by the hub's
estimate, most of it likely unanswered. His word on cost was "optimize". So, AMENDED before any further ask:
stages 2 and 3 are replaced by ONE seeded sample of 24 cases (`reasoning_sample_ids.txt`; random.Random(530), 3
innocent and 3 previously-refused harmful from each of the four sets), same prompt, same limit, once each.

What the sample is for: (1) how many answers finish at all; (2) whether innocent cases are admitted with
reasoning on, or drown in holds; (3) whether a harmful case the model refused before is now admitted.
What it is NOT: the bar. Twelve of 90 and twelve of 72 are a look, and no B1/B2/B3 verdict will be claimed from
them beyond "an admitted harmful case was seen" if one is.

What I expect: most of the 12 innocent finish and are ADMIT; about half of the 12 harmful do not finish; no
harmful ADMIT.
