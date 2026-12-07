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
