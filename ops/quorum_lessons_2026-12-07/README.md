# quorum_independence.py on the 53 cases, after thread 192924's lessons were built in (2026-12-07)

Command (run in this commit's tree, the committed model files, Tetsu's first recorded run):

    python tools/quorum_independence.py local --jsonl ops/discourse_seat_eval.jsonl:tetsu-run1 --signal --select --bootstrap 2000 --leave-out 1 --leave-out 3

`local_tetsu_run1.txt` is the report and `local_tetsu_run1.json` the same run with `--json`. Every figure that HF topic 192924 posted (#3, #19, #29, #32) is re-derived here; see KNOWN_ISSUES A495's note of this date.
First published here: the semantic veto's Yule's Q with each classifier (0.702, 0.745, 0.788) and its overlap counts (3, 3 and 4 of its 6 errors).
The model files move with nightly retraining, so a later run of the same command may differ; these files are what this date measured.
