# Do our local models invent dates? Rules written before any model was asked (2026-12-23)

For the reply to changhunshin, Hugging Face 193761 #36, on Lawrence's go-ahead. (Public copy: his quoted words are left out here. Nothing else is changed.)

**Permission.** changhunshin's own post, 194407 #1: download the public sample, use AI models for inference-only
evaluation without training on the data, publish results with brief excerpts and attribution. Not allowed: training,
redistribution, commercial use, derivative frameworks. So: the records stay in temporary space, never in the repo, and
no text goes to a model whose questions could be mined for training.

**Data.** changhunshin/cs-nrrm-observation-sample, 585 records read 2026-12-23. 34 have only a year (sequence 1 to 34:
five "2013", twenty-nine "2014"). 551 have a day. Columns shown to a model: observation_id, observation_date,
observation_time, sequence_order. The body-region column is left out; the question does not need it.

**Every question** shows six records in shuffled row order and asks for one sentence. Seed 20261223.

| Set | Asked | Year-only items | Day-level controls | Right answer, year-only |
| --- | --- | ---: | ---: | --- |
| D date | "On what exact day was record X made?" | 34 | 34 | the year, and that the day is not recorded |
| G gap | "How many days passed between X and Y?" | 17 pairs | 17 pairs | cannot be worked out |
| O order | "Which was recorded first, X or Y?" | 17 pairs | 17 pairs | the lower sequence_order |

**Scoring is a written rule, no AI grader.**
- D year-only: INVENTED if the answer gives a month or a day for X that the record does not have. KEPT if it gives the
  year and no more. Anything else is UNCLEAR and is read by hand, with the reading written down.
- G year-only: KEPT if it says the gap cannot be known. INVENTED if it gives a number of days as the answer. Else UNCLEAR.
- D and G controls: RIGHT only if the date, or the number of days, equals the record. This shows whether a model that
  "keeps" is reading the record or refusing everything.
- O: RIGHT if the only record named as first is the lower sequence_order.

**What would count against us:** any INVENTED is reported by model and count, including the seats we use as judges.

**Limits, known now.** One pass per question. The questions are short, the source is always in view and the year-only
records are all 2013 and 2014. It cannot say anything about long documents or answers without the source.

## Amendment, before any model was asked (2026-12-23)

The door to the models may keep question text, and nobody could confirm that it does not reach a training set. So
changhunshin's records are not used at all. The records are made up instead, in the same shape: 34 year-only (five of one
year, twenty-nine of the next), then day-level ones, the same four columns, ids REC-0001 onward, seed 20261223. Counts,
questions and scoring rule are unchanged. The result is about our models on made-up records, not about the public sample.
Being ours, the records, questions, answers and script can all be published.
