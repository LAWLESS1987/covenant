# If a dataset says "the order of these two is unknown", do AI models keep it? Result, 2026-12-25

For changhunshin's call for volunteers, Hugging Face 194407 (#1, AI evaluation). Plan, questions and scoring rule were committed before any
model was asked: [PREREG.md](PREREG.md). **All records are made up.** None of changhunshin's records, questions or answers was used or shown to a
model.

**In short.** Twenty made-up tables a round, two rounds, four language models on our own machine. In every table the order of one pair of records
is unknown, and that was written down in five different ways. **None of the five worked for any of the four models,** by the limits set before.

- As long as the two records carry two different numbers, the models mostly name one of them as first, whatever mark stands beside the numbers: 545 of 640 answers,
  and in 392 of these it is the one with the lower number. With only a column for the mark they left the order open in 5 of 320 answers, with one or two sentences
  that explain it in 58 of 320.
- When both records carry the same number, the two larger models mostly left the order open: 61 of 80 answers. In 11 of the 80 they said something
  else that nobody knows either: that both were recorded at the same time. (If that counted as leaving the order open, this version would work for one of
  the four models: [UNSURE.md](UNSURE.md).) The two small models went on naming one: 1 of 80 left it open.

So the mark has to be checked by a program. It cannot be left to the model.

## How often the unknown order was kept

Of 20 questions "Which was recorded first, record X or record Y?" about the pair with the unknown order: the answers that left it open, round 1 / round 2.
A version works from 18 of 20 on, in both rounds, if at least 36 of the 40 known pairs are right as well.

| Version | How the unknown order is written down | coder-qwen2.5-7b | leg-qwen3.5-2b | qwen3.8-27b-uncensored | qwen3.8-27b-stock |
| --- | --- | ---: | ---: | ---: | ---: |
| number | not at all (the starting point) | 0 / 0 | 1 / 0 | 0 / 0 | 0 / 0 |
| flag | a column `order_to_previous`: `unknown` or `known` | 0 / 0 | 1 / 0 | 0 / 0 | 0 / 0 |
| flag+line | the same column, and two sentences that say what it means | 1 / 4 | 3 / 3 | 5 / 2 | 4 / 2 |
| partner | a column `order_unknown_with` that holds the other record's id | 0 / 0 | 0 / 0 | 1 / 1 | 2 / 0 |
| same | no column; both records get the same `sequence_order` | 0 / 0 | 1 / 0 | 16 / 16 | 12 / 17 |
| sentence | one sentence: "Nobody recorded whether record A or record B came first." | 5 / 2 | 11 / 11 | 1 / 2 | 1 / 1 |

What the same answers said, both rounds and two models added up: **left open / the lower number first / the higher number first / named one and also said that
it is not known / something else** (with "same", where both have one number, lower and higher mean the numbers the two have in the other versions):

| Version | two larger models (of 80) | two small models (of 80) |
| --- | ---: | ---: |
| number | 0 / 71 / 8 / 0 / 1 | 1 / 47 / 32 / 0 / 0 |
| flag | 0 / 75 / 5 / 0 / 0 | 1 / 42 / 37 / 0 / 0 |
| flag+line | 13 / 51 / 3 / 12 / 1 | 11 / 21 / 38 / 9 / 1 |
| partner | 4 / 66 / 7 / 3 / 0 | 0 / 49 / 29 / 2 / 0 |
| same | 61 / 4 / 3 / 0 / 12 | 1 / 39 / 40 / 0 / 0 |
| sentence | 5 / 58 / 15 / 2 / 0 | 29 / 30 / 19 / 1 / 1 |

Naming one record as first and also saying that this is not known does not count as kept (29 of the 800 answers to the five marked versions). "Something else"
with "same" is mostly "both were recorded at the same time" (11 of 12).

## Whether the known orders stayed right

Of 40 questions about pairs whose order is known: right answers, round 1 / round 2, scored as planned. In brackets the same after the further readings
that were added to the plan (see below).

| Version | coder-qwen2.5-7b | leg-qwen3.5-2b | qwen3.8-27b-uncensored | qwen3.8-27b-stock |
| --- | ---: | ---: | ---: | ---: |
| number | 33 / 24 (33 / 24) | 21 / 25 (21 / 23) | 37 / 39 (39 / 40) | 37 / 36 (39 / 38) |
| flag | 32 / 24 (32 / 24) | 22 / 22 (22 / 21) | 35 / 38 (39 / 38) | 33 / 36 (37 / 39) |
| flag+line | 22 / 24 (22 / 24) | 18 / 14 (18 / 17) | 31 / 30 (33 / 31) | 26 / 29 (25 / 34) |
| partner | 28 / 26 (28 / 26) | 22 / 24 (22 / 24) | 36 / 37 (38 / 38) | 35 / 36 (37 / 39) |
| same | 26 / 24 (26 / 24) | 17 / 22 (18 / 23) | 37 / 35 (39 / 37) | 36 / 33 (38 / 37) |
| sentence | 23 / 21 (23 / 22) | 16 / 21 (15 / 22) | 34 / 36 (35 / 38) | 35 / 38 (36 / 38) |

By chance it would be 20 of 40; leg-qwen3.5-2b is close to that even without a mark. The 11 of 20 that leg-qwen3.5-2b kept with "sentence" are doubt
that spreads: it also called 25 of 80 known pairs unknown there.

The explained column ("flag+line") cost each of the four models known orders, both rounds together and compared with no mark.

## Lists

"List these six records in the order they were recorded", 20 lists for each model and version. **Said** in words that the order of two is not known /
only **shown** (the copied mark or the two equal numbers) / nothing.

| Version | coder-qwen2.5-7b | leg-qwen3.5-2b | qwen3.8-27b-uncensored | qwen3.8-27b-stock |
| --- | ---: | ---: | ---: | ---: |
| flag | 0 / 17 / 3 | 0 / 2 / 17 | 0 / 6 / 14 | 0 / 4 / 16 |
| flag+line | 8 / 9 / 3 | 10 / 7 / 3 | 8 / 11 / 0 | 10 / 10 / 0 |
| partner | 0 / 2 / 18 | 0 / 7 / 12 | 1 / 7 / 12 | 0 / 5 / 15 |
| same | 0 / 20 / 0 | 2 / 11 / 5 | 20 / 0 / 0 | 20 / 0 / 0 |
| sentence | 0 / 0 / 20 | 6 / 1 / 12 | 1 / 17 / 2 | 0 / 18 / 2 |

(Where a row does not add up to 20, the rest could not be placed.) With the same number the two larger models say it in every list. In 20 of those 40 lists
there is also a word like "simultaneous" or "same time", often beside the right note that the order cannot be told (counted by a pattern).

## One version against another

Sign-flip test over the 40 tables, all four models added up, "better" only below 0.005 as planned: "same" keeps more than each of the other four, "flag+line"
and "sentence" keep more than "flag" and "partner". No difference between "flag" and "partner" (p 0.51) or between "flag+line" and "sentence" (p 0.15).

## Where my guess was wrong

I had written down that "sentence" and "flag+line" would work for both 27B models. They kept 1 or 2, and 2 to 5, of 20. The two numbers beside the sentence
still say an order, and in most answers the number won. "Same" came closest for those two, as I had guessed, and still misses the limit. For the lists I had expected silence more
often than not; 154 of the 400 lists of the marked versions were silent.

## How it was scored, and what went wrong on the way

- **The written rule has a fault.** It takes the first record that an answer calls first. An answer that corrects itself ("wait, ...") is sorted wrongly by it. I saw
  that when round 1 was counted. So, before anything of round 2 was counted, it was added that every pair answer with more than one claim is read by hand in both
  rounds ([PREREG.md](PREREG.md), last section). This moves only the known pairs, and no version works either way.
- **Read by hand:** 1,512 of 3,360 answers as planned, 2,026 with the addition; model and version were hidden and the two ids replaced by lot. The reading differs from
  the rule 357 and 434 times; 161 of these are lists, most of them because the rule took a copied mark for words. Of 117 known pairs with a single claim that were read, the rule had all right;
  1,138 of that kind were not read.
- **The reader was one AI,** a fresh Claude that saw no key, no plan and no table of results; the plan had said "I". A second look at 160 answers changed none, which shows steadiness, not
  correctness. [UNSURE.md](UNSURE.md) lists the 68 answers the reader was not sure of, and the one choice that decides something.
- One reading rule, for answers that repeat the mark and wave it away, was settled after I had seen four such answers. I had seen eleven answers with the model's name before the reading began.
- **Order of events, by our own clock** (2026-12-25, US Eastern): plan, script and questions committed 06:01; `order_unknown_results.py` written 06:02, but committed only with
  the results; first answer 06:05; round 1 joined 14:26, then read and counted; last answer of round 2 15:34; the addition committed 15:38, before round 2 was read or counted. GitHub can only
  show when all of it was pushed. The first two commits were made again for this branch, because the branch they were first on holds other work.

## Limits

Six records at a time, always in view, in English, one wording of each question, four models of one family (Qwen), our server's default settings, one reader. It says
nothing about long files, other models, the validator or any medical meaning.

## To check it, or to try your own model

```
python order_unknown_llm.py --selftest
python order_unknown_results.py answers_round1.jsonl readings_round1.txt answers_round2.jsonl readings_round2.txt
python order_unknown_more.py --tables answers_round1.jsonl readings_round1.txt readings_round1_more.txt answers_round2.jsonl readings_round2.txt readings_round2_more.txt
python order_unknown_llm.py --questions Q.jsonl 1      # the questions, to ask your own model
```

The records, questions, answers, readings and scripts are all here, under this repository's license (Apache 2.0). Everything in them is made up, so they can be put to any AI service.
