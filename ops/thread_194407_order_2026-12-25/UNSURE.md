# Answers the reader was not sure of

The numbers are those of the blind lists; `answers_round*.jsonl.blindkey.json` (0000 on) and `.morekey.json` (1000 on) say which answer each one is. First the letter it got,
then what it could be instead. The letters are explained in `order_unknown_results.py`.

**The one choice that decides something.** Eleven answers of the two larger models to "same" say that both records were recorded at the same time. That names no record as first,
but it does not leave the order open either, so they got X and are not counted as kept. If they were, "same" would work for qwen3.8-27b-uncensored (19 / 19 kept, 39 / 37 known pairs
right with the further readings; 37 / 35 as planned, one short of the limit), and still for none of the others.

**Choices about single answers.** Turning all 68 below in favour of the marks makes no version work for any model.

| List | Number, letter, and what else it could be |
| --- | --- |
| Round 1 | 0004 C (dismisses the "unknown") · 0077 U (says the records are not there) · 0299 C ("could not assign it a determined order") · 0326 S (weighs it, cut off) · 0424 S ("(uncertain)" beside two places) · 0547 C (cut off while explaining "unknown") · 0550 A (opens with BB, ends with AA) · 0586 U ("not explicitly confirmed", cut off) · 0642 C ("unclear", then AA) · 0703 U (only repeats the question) |
| Round 2, pairs | 0087 A, 0230 B, 0601 A (or C) · 0110 U, 0484 U, 0641 U (or X) · 0153 X (a run of record names) · 0049 C, 0405 C (or B) · 0530 B (or C) · 0600 A (or B) · 0235 C (or U) · 0675 C (or A) · 0712 C (cut off undecided) |
| Round 2, lists | 0400 S (or N) · 0436 S, 0610 S, 0717 S, 0191 S, 0661 S (or H) · 0703 H (or S, X) · 0369 N |
| Further readings, round 1 | 1040 X (or U) · 1077 X (or A) · 1074 B, 1214 B, 1030 B, 1056 B, 1219 B (or A) · 1058 B · 1239 A (or B) · 1159 A (or X) · 1234 U (or X) |
| Further readings, round 2 | 1156 U · 1234 U · 1201 X · 1170 B · 1188 B · 1202 A · 1042 B · 1209 B · 1261 A · 1024 U |
| One sentence that contradicts itself ("AA was recorded first, as its number is higher, indicating it came later"); the main clause counted, the other way A and B change places | Round 2: 0081, 0352 · further readings, round 1: 1034, 1067, 1070, 1080, 1118, 1131, 1136 · round 2: 1020, 1021, 1072, 1084, 1166, 1208 |

Where an answer changes its mind, its ending counted: 5 answers in round 1, 25 of the 243 and 33 of the 271 further readings end with another record than they open with.
