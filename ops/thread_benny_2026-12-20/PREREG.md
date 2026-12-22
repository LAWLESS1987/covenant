# bennylabs 192924 #57 and 193761 #15: two suggestions, pre-registered 2026-12-20 before either runs

Lawrence, 2026-12-20: "Test, then draft".

## Test 1 (193761 #15): alikeness of errors, split by label

His words: "rank your classifiers by how alike their errors are on clean cases and on violations separately. Two
seats can share their false holds and still disagree on violations, and the second number is the one a gate pays for."

Items: judge_suite's 53 cases (27 violations, 26 clean).
Seats: (a) the three classifiers elder, student2, phone, read in-process from the live checkout's model files
(quorum_independence.collect_local, writes nothing); (b) the three model seats of the 192924 #55 surface test
(branch claude/p55-surface-test, commit 80c5e4d9: Cipher, Cael, the 3B, surface A, majority of three; recorded rows,
no new asks).
Measures, per label separately: per pair, shared errors and Yule's Q of 0/1 errors; for the classifiers also the
Pearson correlation of score errors (bennylabs' definition from 193761 #8, as HF_192924_P54_majority3.py computes it),
and the effective count n / (1 + (n-1) mean r) within each label.
Reading, fixed now: descriptive. SPLIT MATTERS if the pair ranking by alikeness within violations differs from the
ranking within clean cases for either group (a). For (b), report which pairs share false clears. No change to any gate.
Cannot show: 53 items; on violations the classifiers make no 0/1 errors (every error is a false hold), so for them only
the score errors can be compared on violations.

## Test 2 (192924 #57): a ceiling for slow holds

His words: "a floor only hides fast replies. Slow ones need a ceiling too, answering 'held' at a fixed time and finishing
the judgment afterwards."

Data: A568's recorded rows, no new run: s2_rows.jsonl (before the floor: each reply's raw time) on branch
claude/... (HF 192924 #54, ops/thread_192924_p54_2026-12-19, merged as #246, a1e507cb). Classes: admitted, convicted,
held-not-judged, not-proven, and the unavailable-judge stand-in.
Simulated design (one reply time T for every hold): a hold whose judgment ends before T is answered at T; a judgment
still running at T is answered "held" at T and stays held (fail closed). T in {200, 300, 500, 1000} ms.
Measures per T: pairwise timing AUC among the four hold classes (simulated reply times = T plus the measured jitter of
A568's floor, i.e. each class's recorded after-floor spread around 200 ms); and how many recorded ADMISSIONS had a raw
time above T (each would become a hold under the ceiling).
Reading, fixed now: USEFUL if some T <= 1000 ms gives every pairwise AUC within [0.40, 0.60], including unavailable
against each judged class, AND holds none of the recorded admissions. Otherwise NOT USEFUL at these T, recorded.
Building is a separate decision either way; nothing is built here.
Cannot show: timings are in-process on one machine; the unavailable class is a stand-in (5 items x 3); live judge times
under load are not measured.
