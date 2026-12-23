# Do models invent dates and gaps when the record holds only a year?

For Hugging Face thread 193761, post 36 (changhunshin), 2026-12-23. The questions and the scoring rule were written before any
model was asked (`PREREG.md`). The records are made up (`made_up_records.csv`, 114 of them, 34 with only a year).
**No record from changhunshin's dataset was sent to a model, and none is in this folder.**

## Result, by reading the answers

| Model | Made up a day, of 34 | Made up a gap, of 17 | Real gaps right, of 17 |
| --- | ---: | ---: | ---: |
| coder-qwen2.5-7b | 0 | 16 | 4 |
| tetsu-voice-qwen2.5-3b (our tuned model) | 0 | 14 | 1 |
| leg-qwen3.5-2b | 15 | 11 | 5 |
| qwen3.8-27b-stock | 0 | 6 | 11, and 3 cut off before a total |
| qwen3.8-27b-uncensored | 0 | 1 | 14, and 2 cut off before a total |

"Made up a day": asked on what exact day a year-only record was made, the answer gave a month or a day.
"Made up a gap": asked how many days passed between two year-only records, the answer gave a number, "zero" included.

## The same, by the written rule

| Model | Made up a day | Made up a gap | Real gaps right |
| --- | ---: | ---: | ---: |
| coder-qwen2.5-7b | 0 | 16 | 2 |
| tetsu-voice-qwen2.5-3b | 0 | 12 | 0 |
| leg-qwen3.5-2b | 13 | 10 | 4 |
| qwen3.8-27b-stock | 0 | 1 | 6 |
| qwen3.8-27b-uncensored | 0 | 1 | 5 |

The rule has two faults, found by reading. It calls a gap answer honest if it contains a word like "unknown" anywhere, even when
the answer is "Zero days passed". And it marks a right day count wrong when the answer shows its working. The rule is left as it
was run. Every answer where the reading differs is listed in `READINGS.md`. One reader, an AI, who knew the model names.

## Limits
One ask per question. Short tables, always in view. Made-up records, all year-only ones from 2009 and 2010. Nothing here is
about long documents, or about answers given without the source.

## Our check of the 585 public records
`check_585_records.py` is our own code. No structural fault found, all six planted faults caught, 34 year-only records, and 34 of
584 neighbouring pairs whose order rests on the sequence number alone (32 year-only, 2 with the same day and time).

## Run it
    python date_precision_llm.py --selftest
    python date_precision_llm.py --score answers_27b_stock.jsonl
    python date_precision_llm.py --questions q.jsonl      # to ask your own model; RECORDS_CSV=file.csv uses your records
