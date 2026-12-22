# What we learned with bennylabs, and where each lesson lives

Lawrence, 2026-12-22: *"Ensure what we've learned with Benny integrated also."*

bennylabs and Covenant have compared judge tests on the Hugging Face forum since the start of December (topics 192924,
193205, 193761 and 194063). This page lists each lesson, what our own test of it said, and where it is in the system.
A lesson that failed our test, or that we could not decide, is listed too. The thanks belong to bennylabs, and to
nootxlm and changhunshin, who asked two of the questions.

## In the system

| Lesson | Our test | Where it is |
|---|---|---|
| Every hold should give a sender the same reply, with the same delay; the reason stays inside. | One reply shape instead of 16; timing no longer separates the judged holds. An unavailable judge still shows by its time. | A568, `test_a568_uniform_hold_reply.py` |
| A vote that cites a record counts only if plain code finds the record. | With a judge that says clean, 4 of 9 such claims were admitted before; 0 of 9 after. | A569, `test_a569_cited_record.py` |
| A warm prompt cache can change an answer at temperature 0. | Wording changed on 2 of 3 models. On SmolLM3 one warm run differed from two agreeing cold runs on 3 of 80 verdicts. | `docs/JUDGE_LOOP.md`: record the cache condition, compare a model with itself cold |
| (Found while preparing that test.) The laptop's model server had no limit on its prompt cache. | The old arguments fail the new check; the new ones pass. | `--cache-ram 256` in `covenant_model.py`, check N5 in `test_a269_model_one_slot.py` |
| A date more exact than its source should fail, however plausible it sounds. | Our draft checker did what such a rule would in 2 of 5 cases; now 5 of 5. | A576, `tools/draft_precheck.py` (PRECISION) |
| A rule that reads only dates misses events told in the wrong order. | Two checks, both directions. | A576, the same tool (ORDER, a warning to read) |
| Judges that share their errors are worth fewer votes than their number. | Our five judges carry about 1.72 independent votes. | A495, `tools/quorum_independence.py` |
| Alikeness should be split by label, not pooled. | Our three classifiers are worth about 1.1 votes on violations and on clean cases alike. | `ops/thread_benny_2026-12-20/RESULTS.md` |

## Tested, and not built

| Idea | What our test said | Record |
|---|---|---|
| A second look at only the items a judge abstained on. | Failed its bar: each second judge cleared violations or freed too few clean items. | `ops/thread_192924_p54_2026-12-19/RESULTS_s1.md` |
| One fixed reply time for every hold. | The bar we set fails two times in three even on identical classes, so the result decides nothing. | `ops/thread_benny_2026-12-20/RESULTS.md` |
| Labels saying who wrote a memory and who confirmed it. | Undetermined: labels helped in every valid run, but our noise rule was badly set and was not moved afterwards. | `ops/benny_tests_2026-12-05/RESULTS.md`, T2 and T3 |
| Stopping a model that repeats itself. | Not needed: the worst model did it in 2.97% of answers, under the 5% line. | the same file, T5 |
| Showing a judge the same facts in a different form (nootxlm). | Undetermined: one of three seats moved. | `ops/thread_192924_p55_2026-12-19/RESULTS_stage1.md` |

## Reported by bennylabs, not measured here

From their paper, *Can AIs Predict Which Ideas Will Work?* (bennylabs.org/answer-checked-ledger/paper/):

- Asking about 100 rules at once cost the strongest judges 3 to 4 points. `docs/JUDGE_LOOP.md` now asks for the batch
  size beside each result.
- All nine judges missed winners more often than they passed losers. Ours lean the same way: on our 53 labelled cases
  every outright error of our three classifiers is a false hold.
- Outside judges add little where the strong ones fail together.
- Use a written rule and an AI grader together. The rule is exact for what can be written down; the grader catches
  errors nobody wrote a rule for.

## Still open

- Three ideas for the disk clean-up tool: delete in a later run than the one that sets aside, write the full list of
  paths into the log row, and raise an alarm when a run stops halfway. They are listed on pull request 239, a draft
  on hold.
- A timed-out judge can still be told apart by how long its refusal takes (A568).
- The joint rating kit (RC1): their dates are not confirmed. January 20 for ratings and January 31 for finishing
  still stand as the fallback.

## What this page does not cover

It was built from our reply ledger for December 4 to 22, the test folders named above, and the A568 and A569 records.
It is not a full reading of the four topics, so a lesson that never reached those files is not here.
