# Corrections to this folder

Nothing above or beside this file was rewritten. What was wrong stays as it was, and is corrected here.

## 2026-12-24: the length limit used for the reading, and one answer not read to its end

changhunshin asked in Hugging Face thread 193761, post 46, whether the 330-character limit in the blind-reading output affected any answer.

- `real_sample_test.py`, line 185, cuts each masked answer at 330 characters. The reading was not done with that limit. It was done
  with a copy that differs only on that line, where the limit is 900. That copy is what should have been published.
- 214 masked answers were read: the 212 year-only answers in `README.md`, and 2 about dated records. 207 are 330 characters or
  shorter. Seven are longer. Six of those are under 900 and were read whole.
- The seventh, from qwen3.8-27b-uncensored, is 1,562 characters long. It was read to character 900 and counted as made up. A script
  has since split it into 13 sentences; the last one gives a number of days, which fits that count. The last 662 characters have
  not been read.
- So "every gap answer" was read, as `README.md` says, but one of them not to its end. No count changes.

## 2026-12-24: which models had seen a record when the plan was written

- `PREREG.md` (its title and its amendment) and `README.md` say the plan was written before any model saw a record. That is true of the
  models that were tested. It is not true of Claude, which wrote the plan: it had already seen three complete records and one full
  question.
- The test script was fixed before the run, and no count changes. changhunshin was told in post 47 of the same thread.
