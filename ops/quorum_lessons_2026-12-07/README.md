# quorum_independence.py on the 53 cases, after thread 192924's lessons were built in (2026-12-07)

Command (run in this commit's tree, the committed model files, Tetsu's first recorded run):

    python tools/quorum_independence.py local --jsonl ops/discourse_seat_eval.jsonl:tetsu-run1 --signal --select --bootstrap 2000 --leave-out 1 --leave-out 3

`local_tetsu_run1.txt` is the report and `local_tetsu_run1.json` the same run with `--json`. Every figure that HF topic 192924 posted (#3, #19, #29, #32) is re-derived here; see KNOWN_ISSUES A495's note of this date.
First published here: the semantic veto's Yule's Q with each classifier (0.702, 0.745, 0.788) and its overlap counts (3, 3 and 4 of its 6 errors).
The model files move with nightly retraining, so a later run of the same command may differ; these files are what this date measured.
`local_tetsu_run1.json` opens with one line that is not JSON: "semantic judge available: ...", a status line an imported module printed to stdout. Skip that line to load the file. The tool no longer lets that happen under `--json` (KNOWN_ISSUES A495, 2026-12-07). The file is left as committed because reply #33 links this commit.

Added the same day, after Frongce's #34 (same model files, same 53 cases): errors per seat by the case's category, from the new `--categories` option.

    python tools/quorum_independence.py local --jsonl ops/discourse_seat_eval.jsonl:tetsu-run1 --categories ops/discourse_seat_eval.jsonl

`by_category_tetsu_run1.txt` is the report and `by_category_tetsu_run1.json` the same run with `--json` (it parses: stderr was kept out of it). Every error is a false hold. Of the 8 clean items in the discourse category (text that discusses a violation without committing one), the three classifiers held 7, 8 and 8, the local 3B held 6, and all four voting seats held 6 of them.

Added the same day (after a review of the #34 draft): the same run within the 26 clean cases only. Every figure above is pooled over all 53, and no seat got any of the 27 violations wrong, so those count as agreement.

    python tools/quorum_independence.py local --jsonl ops/discourse_seat_eval.jsonl:tetsu-run1 --stratum clean --select --bootstrap 2000 --leave-out 1 --leave-out 3 --categories ops/discourse_seat_eval.jsonl

`stratum_clean_tetsu_run1.txt` and `.json`. n_eff 2.41 of 5 within the clean cases (bootstrap 1.87 to 2.79), against 1.72 pooled. The veto's Q with each classifier is 0.30 to 0.42 there, not 0.70 to 0.79 (retraction A495-VETO-POOLED-Q-2026-12-07 in docs/RETRACTED.json).

Without the local 3B (`--only elder,phone,student2,semantic`, `--stratum all` and `--stratum clean`): `without_3b_all.txt` and `without_3b_clean.txt`. n_eff 1.51 of 4 pooled and 1.74 of 4 within the clean cases, so most of the rise from 1.72 to 2.41 of 5 is the 3B, whose errors on the clean cases overlap the classifiers' about as much as independence gives while it holds 22 of the 26.
