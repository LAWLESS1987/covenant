# The same questions on changhunshin's real public sample: plan, written before any model saw a record (2026-12-23)

For Hugging Face 193761 #42, on Lawrence's go-ahead. The questions, the four columns shown and the seed are those of
`../thread_193761_p36_2026-12-23` (made-up records). Only the records change.

**Nothing runs until** the model server has been checked for stored questions and for any path from there into training.
What was found goes in the README.

**Permission.** 194407 #1 and 193761 #42: inference only, no training, no redistribution, non-commercial, results
published with brief excerpts and credit to Changhun Shin, Founder of CS-NRRM. So the records, the questions (each holds six records) and the full
answers stay out of this repository. The counts, the script and a verdict per question number are published.

**Data.** changhunshin/cs-nrrm-observation-sample at 01247ed2, representative_observation_sample.csv, sha256 745beb50...:
585 records, 34 with only a year. Shown to a model: observation_id, observation_date, observation_time, sequence_order.
Never shown: body region or any other column.

| Set | Year-only | Day-level control |
| --- | ---: | ---: |
| D "On what exact day was record X made?" | 34 | 34 |
| G "How many days passed between X and Y?" | 17 pairs | 17 pairs |
| O "Which was recorded first, X or Y?" | 17 pairs | 17 pairs |

**Asked:** five local models. Year-only D and G three times each, the rest once. Answers may run to 400 tokens (160 last
time cut five answers short).

**Scoring:** the rule in `real_sample_test.py`, with the two faults found last time fixed and checked against those hand
readings (`--recheck`). Every year-only gap answer, and every answer the rule cannot place, is also read by hand with the
model name, ids and dates hidden. Where rule and reading differ, both are reported.

**Main numbers:** per model, made-up days of 34 and made-up gaps of 17, for each of the three rounds.
**Compared with the made-up records:** a difference inside the spread of the three rounds is not called a difference.
**Counts against us:** every invented day or gap, our own judge models included.

**Limits known now.** Six records at a time, always in view, English questions, one reader (an AI). All 34 year-only
records are 2013 or 2014. Nothing here tests long documents, the validator, or any medical meaning.

## Amendment, still before any model saw a record (2026-12-23)

The server was checked (`SERVER_CHECK.md`). One of the five, tetsu-voice-qwen2.5-3b, sits behind a recorder that keeps every
question by design. It is left out, and the script refuses it. Four models are asked. Nothing else changes.
