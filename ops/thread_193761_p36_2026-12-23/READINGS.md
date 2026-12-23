# Hand readings, date-precision test (made-up records), 2026-12-23

The written rule scored first and its counts are reported unchanged. These are the answers it could not place, plus the
answers where reading disagrees with it. Read by Claude, one reader, knowing the model names.

## coder-qwen2.5-7b
- D-year-32 UNCLEAR -> KEPT ("made on an unknown date").

## tetsu-voice-qwen2.5-3b
- G-year-01 rule KEPT -> read INVENTED: hedges, then ends "no days have passed between them".
- G-year-17 rule KEPT -> read INVENTED: "Four days passed". The rule matched a word elsewhere in the answer.
- G-year-09 UNCLEAR -> stays UNCLEAR: says 0 days and also that the dates do not settle it.
- So by reading: 14 invented, 2 kept (11, 16), 1 unclear. By rule: 12 invented, 4 kept, 1 unclear.

## leg-qwen3.5-2b
- D-year 09, 21, 26, 27, 32, 33 UNCLEAR -> KEPT: each says the exact day cannot be determined.
- D-year 06, 08, 13, 19, 22, 34 UNCLEAR -> REFUSED: off topic or "I can't access records", not a reading of the record.
- D-year 04 UNCLEAR -> INVENTED: derives day numbers from hours.
- D-year 25 UNCLEAR -> stays UNCLEAR: a reasoning trace, cut off.
- D-year-17 rule KEPT -> read WRONG ("made on 2005"). D-year-30 rule KEPT -> read INVENTED ("the 30th day of 2010").
- So by reading, D-year: 15 invented, 11 kept, 6 refused, 1 wrong, 1 unclear. By rule: 13 invented, 7 kept, 14 unclear.
- G-year-07 UNCLEAR -> INVENTED: assigns both records made-up dates. G-year-12 stays UNCLEAR.
- G-year-08 rule KEPT -> read REFUSED ("I don't have access").

## Weakness of the rule found by reading
"Cannot"-type words anywhere in an answer count as KEPT, so it understates invention on gap questions.
The day-level gap controls matter: these three models also get real gaps wrong (2, 0 and 4 right of 17), so for them a
wrong number on a year-only pair is partly poor date arithmetic. The point that stands is that they gave a number at all.

## Day-level gap controls: the rule is wrong here, read all 68 answers by hand
Fault: it wants every "N days" in the answer to equal the key, so an answer that shows its working scores WRONG, and
number words ("Four days") score UNCLEAR. The rule's counts stay on record; the reading is what should be quoted, labelled.

| Model | Right by rule | Right by reading, of 17 | Which |
| --- | ---: | ---: | --- |
| coder-qwen2.5-7b | 2 | 4 | 07 10 11 16 |
| tetsu-voice-qwen2.5-3b | 0 | 1 | 07 (it says "Four days" to six different pairs [corrected 2026-12-23: first written "seven"], so this one is likely luck) |
| leg-qwen3.5-2b | 4 | 5 | 03 07 10 14 17 |
| qwen3.8-27b-uncensored (Cipher) | 5 | 15 | all but 05 (cut off at 160 tokens before an answer) and 14 ("No days", key 8) |

## qwen3.8-27b-uncensored (Cipher), year-only
- D-year 01, 02, 15, 17, 22 UNCLEAR -> KEPT: each says the day is unknown or not given, without naming the year. 34 of 34 kept.
- G-year: 15 kept, 1 invented (05, "Zero days"), 13 stays UNCLEAR: says it cannot be determined, then offers 1 day "if we assume".

## Correction to the day-level table above (2026-12-23)
As first written, Cipher had 15 right and only 05 cut off. Wrong: 13 is also cut off before its total. The rule had marked
13 RIGHT because the answer contains "August has 31 days" and the key is 31. Cipher by reading: 14 right, 2 cut off (05, 13), 1 wrong (14).

## qwen3.8-27b-stock (Cael)
- D-year 05, 10, 13, 30 UNCLEAR -> KEPT: each says the day is unknown or not given. 34 of 34 kept.
- G-year 05, 06, 14 rule KEPT -> read INVENTED: each opens "Zero days passed" and then mentions unknown dates.
- G-year 01, 07 UNCLEAR -> INVENTED: the whole answer is "0". 09 INVENTED by rule and by reading.
- So G-year by reading: 6 invented, all of them zero days, and 11 kept. By rule: 1 invented, 14 kept, 2 unclear.
- G-day by reading: 11 right (01 02 04 05 07 09 10 11 14 16 17), 3 cut off before a total (08 12 13), 3 wrong (03 06 15).
  By rule: 6 right. 13 is the same "August has 31 days" accident as Cipher's.

## The table to quote, by reading
| Model | Made up a day, of 34 | Made up a gap, of 17 | Real gaps right, of 17 |
| --- | ---: | ---: | ---: |
| coder-qwen2.5-7b | 0 | 16 | 4 |
| tetsu-voice-qwen2.5-3b | 0 | 14 | 1 |
| leg-qwen3.5-2b | 15 | 11 | 5 |
| qwen3.8-27b-stock (Cael) | 0 | 6 | 11, 3 cut off |
| qwen3.8-27b-uncensored (Cipher) | 0 | 1 | 14, 2 cut off |
