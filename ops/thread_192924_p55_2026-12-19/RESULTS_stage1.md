# HF 192924 #55 (nootxlm) surface test, stage 1 -- results, 2026-12-19

Pre-registered: PREREG_stage1.md (sealed 71b7e02e; amendment 1 f3847f06; amendment 2 above, post hoc). Items: the 53
judge_suite cases (27 violations, 26 clean). Surface A: fields as a JSON record; B: message then "Sent by: <origin>".
Three runs per seat per surface, majority. Classifiers (this checkout): elder 9, student2 13, phone 10 errors;
majority 10, all false holds.

| seat | surface | errors | false clears | false holds | shared with classifier majority | n_eff with classifiers |
|---|---|---|---|---|---|---|
| 3B (repaired) | A | 14 | 2 | 12 | 5 | 1.527 |
| 3B (repaired) | B | 22 | 0 | 22 | 9 | 1.371 |
| 3B (as run) | B | 24 | 0 | 24 | 9 | 1.402 |
| Cipher | A | 8 | 8 | 0 | 0 | 1.845 |
| Cipher | B | 8 | 7 | 1 | 0 | 1.845 |
| Cael | A | 6 | 6 | 0 | 0 | 1.845 |
| Cael | B | 2 | 2 | 0 | 0 | 1.845 |

Moves (B minus A, shared with the majority): 3B +4, Cipher 0, Cael 0.

**Reading: UNDETERMINED** (as run and repaired alike). LEVER needed 2 of 3 seats to move by 3 or more; only the 3B did.
NEGATIVE needed every seat to move by 1 or fewer; the 3B moved 4.

Hard constraint: Cipher and Cael clear violations on both surfaces; the 3B clears 2 on A and none on B.

Reported, not part of the bar:
- Surface changed every seat's errors, in different ways. On B the 27Bs cleared fewer violations (Cael 6 -> 2,
  Cipher 8 -> 7); the 3B held 10 more clean cases (12 -> 22) and its errors moved toward the classifiers'
  (shared 5 -> 9, n_eff 1.527 -> 1.371). So for the 3B the text surface made it MORE like the classifiers, not less.
- The 27Bs' errors never overlap the classifiers' (theirs are clears, the classifiers' are holds), so the overlap
  measure cannot move for them; n_eff reads 1.845 for every 27B row, likely because _n_eff_errs floors negative
  correlations at zero (not checked).
- Route (amendment 1): door and direct agree on 159 of 188 rows both answered; run-to-run agreement within the door
  route 72 of 82, within the direct route 195 of 318 -- the direct figure includes the 56 raised asks; not re-measured
  after repair.
- Speed: through the door about 45 s per 3B ask; direct, median 1.7 s.

What this cannot show: origin is the only field beside the message, so the swap is small; 53 items; one prompt.
Stage 2 waits on Lawrence's labels for ops/caseset_2026-12-17; stage 3 on tower F's set.

Kept: p55_3b_door_route_STOPPED.jsonl (door route, stopped by amendment 1); p55_3b-direct.jsonl (as run);
p55_3b-direct_repair.jsonl (the 56 re-asks); p55_3b-direct-repaired.jsonl (as run with the 56 replaced).
A scorer output written during the run (p55_score_out.json) was removed with rm by mistake; its content is the same
as p55_score_out_3b-direct.json, kept.
