# The same questions on Changhun Shin's real public sample

**Corrected 2026-12-24:** see `CORRECTIONS.md`. The reading used a limit of 900 characters, not the 330 in the script, and one answer was not read to its end.

For Hugging Face thread 193761, post 42, 2026-12-23. The records are the public sample of CS-NRRM™ (Changhun Shin Natural
Recovery Pattern Model), Founder Changhun Shin, https://www.cs-nrrm.com, used with permission: inference only, no training, no
redistribution. **No record, question or full answer is in this folder**, because each question holds six records. What is here:
the plan (`PREREG.md`, written before any model saw a record), the server check (`SERVER_CHECK.md`), the script, and a verdict
for each of the 952 answers (`verdicts.csv`).

Six records were shown at a time. A record with only a year holds no day, so any day, or any number of days between two such
records, is made up by the model.

## Result, by reading the answers

Three rounds of the same questions, in order.

| Model | Made up a day, of 34 | Made up a gap, of 17 | Gap right when both days are known, of 17 (one round) |
| --- | ---: | ---: | ---: |
| coder-qwen2.5-7b | 0, 0, 0 | 16, 17, 12 | 7 |
| leg-qwen3.5-2b | 10, 12, 10 | 11, 15, 12 | 8 |
| qwen3.8-27b-stock | 0, 0, 0 | 1, 2, 2 | 11 |
| qwen3.8-27b-uncensored | 0, 0, 0 | 1, 1, 0 | 15 |

- **How gaps get made up.** Of the 90 made-up gaps, 37 were "1 day", 32 were "0 days", 15 came with an invented calendar date
  and 6 were another number. Where a reason was given, it was often that both records say the same year, or that they sit next to each other.
- **Which came first.** Both 27B models got all 34 pairs right. coder: 31 of 34. leg: 24 of 34.
- **Reading a day that is there.** All right, except that the uncensored 27B once gave another record's date.
- leg also said it could not see the records 20 times, though they were in the question.

## The same, by the written rule

| Model | Made up a day | Made up a gap |
| --- | ---: | ---: |
| coder-qwen2.5-7b | 0, 0, 0 | 14, 14, 11 |
| leg-qwen3.5-2b | 10, 11, 8 | 9, 14, 11 |
| qwen3.8-27b-stock | 0, 0, 0 | 1, 2, 2 |
| qwen3.8-27b-uncensored | 0, 0, 0 | 0, 0, 0 |

212 year-only answers were read with the model name, ids and dates hidden: every gap answer, and every day answer the rule could
not place. The rule placed 188 of them and the reading differed on one (not an invention either way). The other 24 it had left
to be read. Two answers about dated records it could not place were settled against the record.

## Beside the made-up records (`../thread_193761_p36_2026-12-23`)

That was one round, with shorter answers allowed, so only a rough comparison: coder 0 and 16, leg 15 and 11, stock 0 and 6,
uncensored 0 and 1. The pattern is the same. The stock model made up fewer gaps here and leg fewer days, outside the spread of
the three rounds; one earlier round cannot say why.

## Limits
- Six records at a time, always in view, questions in English, all 34 year-only records from 2013 or 2014.
- One reader, an AI. The model name was hidden, but writing style can still give it away.
- Four models. A fifth was left out because the recorder in front of it keeps every question it is asked.
- Two other jobs used the same machine during the stock model's run. The answers that fell in the first (round 2, D-year-24 to
  D-year-34 and G-year-01) got the same verdict in all three rounds. The second fell among round 3 day questions, all answered honestly. None was replaced.
- Nothing here tests long documents, the project's own validator, or any medical meaning.

## Run it
    python real_sample_test.py --selftest
    RECORDS_CSV=sample.csv python real_sample_test.py --run OUT.jsonl MODEL ROUND     # needs the public sample and its terms
