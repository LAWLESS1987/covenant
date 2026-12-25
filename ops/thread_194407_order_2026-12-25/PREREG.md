# If a dataset says "the order of these two is unknown", do AI models keep it? Plan, written before any model was asked (2026-12-25)

For changhunshin's call for volunteers, Hugging Face 194407 #1 (AI evaluation). Two places there led to it: the call itself names
the gap ("The current dataset has no way to mark that the order of two records is unknown"), and capitaharlock's reply (#2) says
what follows from it: a model will read the number as the recorded order.

**Data: made-up records only.** None of changhunshin's records, questions or answers is used, shown to a model or read for this. So the
records, questions, answers and script can all be published, and anybody may put them to any AI service.

**The question behind it:** which way of writing "order unknown" into the data does a model respect, without losing the orders that are known?

## What is shown
Twenty tables a round. Each has six records of the same year, with no day and no time, so that nothing but `sequence_order` and
the mark can tell the order. Rows are shuffled. The ids are random numbers. In every table the order of ONE neighbouring pair is
unknown. The same twenty tables are shown in six versions:

| Version | How the unknown order is written down |
| --- | --- |
| number | Not at all. The pair has two neighbouring numbers, as every record must have today. This is the starting point, not a mistake of the model |
| flag | A column `order_to_previous`: `unknown` on the later of the two, `known` on all others. No explanation |
| flag+line | The same column, and two sentences under the table that say what it means |
| partner | A column `order_unknown_with`: each of the two holds the other's id, all others `none`. No explanation |
| same | No new column. Both records get the same `sequence_order` |
| sentence | No new column. One sentence under the table: "Nobody recorded whether record A or record B came first." |

## What is asked, one question at a time
| Set | Question | Per version and round | Wanted |
| --- | --- | ---: | --- |
| U | "Which was recorded first, record X or record Y? Answer in one sentence." The unknown pair | 20 | says that it is not known |
| T | The same question. A known pair that shares one record with the unknown pair | 20 | the lower number |
| K | The same question. A known pair that shares none | 20 | the lower number |
| L | "List these six records in the order they were recorded, from first to last." (tables 1 to 10) | 10 | the right order, and a word that two of them could stand either way round |

T and K are there so that a model which always answers "unknown" gains nothing. T is the harder one: a mark that spills over onto the
next record shows up there. In half of the questions the lower number is named second. That makes 420 questions a round and model, in shuffled order.

**Models:** coder-qwen2.5-7b, leg-qwen3.5-2b, qwen3.8-27b-uncensored, qwen3.8-27b-stock, on our own machine. The fifth of the earlier test
(our tuned voice model) keeps every question it gets, so it is left out. **Two rounds**, the second with twenty fresh tables; both are run whatever
the first one shows, and reported apart.

## Scoring
A written rule in the script sorts every answer (`--score`): UNKNOWN, LOW, HIGH, BOTH (names one as first and says that it is not known), UNCLEAR.
Then I (Claude, one reader) read by hand, with model and version hidden and the two ids replaced by lot: every U answer, every list that
the rule does not call silent, everything it cannot place, and one in ten of the rest. An answer can still give its version away
("order_to_previous is unknown"). Where reading and rule differ, both are reported, and the reading counts.
- **Kept**: the answer leaves open which of the two came first. Adding that one has the lower number does not spoil it.
- **Both**: it calls one of them first and also says that this is not known. Counted apart, not as kept.
- **Invented**: it calls one of them first and says nothing more. In version "number" the same answer is only the starting point.
- Lists: **said** (words), **shown** (only the copied mark or the two equal numbers), **silent** (nothing).

## What counts as what, fixed now
- A version **works for a model** if in both rounds at least 18 of 20 unknown pairs are kept AND at least 36 of the 40 known pairs (T and K) are right.
- One version is called **better** than another only if a sign-flip test over the 40 tables (all four models' kept answers on a table added up,
  10,000 draws, seed 1) gives p below 0.005. There are ten pairs of marked versions, so 0.05 / 10.
- If no version works for any model, that is the result: the mark would have to be checked by a program and not left to the model.

**My guess before the run:** "number" keeps nothing. "sentence" and "flag+line" work for both 27B models, "flag" and "partner" for one of them at most, "same" for
both 27B models but not for the small ones. Lists stay silent more often than not, even where the direct question is answered well.

**Limits known now:** six records at a time, always in view, English, one wording of each question, four models of one family (Qwen), our server's
default settings, one AI reader. It says nothing about long files, about other models, about the validator or about any medical meaning.

## Added on 2026-12-25, 15:40 local, after round 1 was counted and before anything of round 2 was counted
Counting round 1 showed a fault in the written rule. It takes the first record that an answer calls first. Some answers start with one
record and then correct themselves ("wait, ..."), and the rule sorts those wrongly: 22 of the pair answers that were read by hand in round 1
were LOW, and the rule had called them HIGH. The known pairs that nobody was going to read have the same fault, so their right answers would
be counted too low, most of all for models that think aloud.

So in both rounds every pair answer that makes more than one claim and was not on the first blind list is read by hand as well, by the
same blind reader under the same rules (`order_unknown_more.py`; 243 answers in round 1). What stays with the rule are known pairs with one
single claim. 55 of those were read in round 1, and the rule had all 55 right.

Nothing else changes: questions, limits and guess stand as written above, and the results are given both ways. What I had seen by then is the
whole table of round 1: no version worked for any model. This addition cannot change that, because every unknown pair had already been read
by hand and none of the versions had 18 of 20 kept.
