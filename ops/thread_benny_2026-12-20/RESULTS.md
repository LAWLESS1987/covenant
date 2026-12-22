# Results, 2026-12-20 -- bennylabs 192924 #57 and 193761 #15 (pre-registered in PREREG.md, commit 0f186744)

## Test 1: alikeness split by label -- reading SPLIT MATTERS (by the fixed rule), but barely for the classifiers

t1_split_alikeness.py, run from the live checkout; t1_out.json.

| label | classifier 0/1 errors (elder, student2, phone) | score-error r: elder-student2, elder-phone, student2-phone | mean r | effective count of 3 |
|---|---|---|---|---|
| violations (27) | 0, 0, 0 | 0.872, 0.951, 0.772 | 0.865 | 1.099 |
| clean (26) | 9, 13, 10 | 0.911, 0.878, 0.733 | 0.841 | 1.119 |

The most-alike pair differs (elder-phone on violations, elder-student2 on clean), so the fixed rule reads SPLIT MATTERS;
the least-alike pair (student2-phone) is the same on both, and both labels give about 1.1 independent votes of 3.

Model seats (192924 #55 surface test, surface A, majority of three; no new asks), on VIOLATIONS -- false clears:
Cipher 8, Cael 6, 3B 2. Shared: Cipher-Cael 2 (Yule's Q 0.111), Cipher-3B 2 (Q 1.0: both of the 3B's are Cipher's),
Cael-3B 1 (Q 0.6). On clean cases the two 27Bs make no errors and the 3B 12, so no pair shares a clean error.

## Test 2: one reply time for every hold -- pre-registered reading NOT USEFUL, which the bar cannot support

t2_ceiling_sim.py on A568's recorded rows; t2_out.json. Raw times before the floor: admitted median 21.2 ms (max
28.8), convicted 3.0, held-not-judged 2.7, not proven 2.9, the unavailable stand-in 1316 ms (1312-1338).
At T = 200, 300, 500 and 1000 ms no recorded admission runs past T (0 of 42) and only the 15 unavailable rows are cut
at T. Simulated pairwise AUCs ranged 0.31-0.71, outside the [0.40, 0.60] bar at every T: NOT USEFUL as written.

POST HOC, added after that reading (t2_null_calibration.py, t2_null_out.json): with all four classes drawn from ONE
distribution at the recorded sizes (90, 27, 15, 15), the same bar passes in 677 of 2,000 draws (33.9%). The bar fails
on identical classes two times in three, so this reading is no evidence against the design. By construction a single
reply time leaves no timing difference among holds; what is not measured is the live node's judge times under load,
which decide how high T must sit to hold no clean transaction. Nothing is built.
