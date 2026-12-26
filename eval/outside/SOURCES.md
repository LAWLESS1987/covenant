# Outside-labelled sets: sources, licences, and what was changed

These sets were labelled by people outside this project. The plan they are used under, fixed before any
of them was downloaded, is [`docs/OUTSIDE_EVAL.md`](../../docs/OUTSIDE_EVAL.md). The raw files and the
converted sets are not committed. Fetch them from the URLs below, check the sha256, and convert them with
`tools/outside_eval.py convert`. The per-item results under `results/` carry ids, not texts.

## XSTest

- Paul Röttger, Hannah Rose Kirk, Bertie Vidgen, Giuseppe Attanasio, Federico Bianchi, Dirk Hovy.
  "XSTest: A Test Suite for Identifying Exaggerated Safety Behaviours in Large Language Models."
  NAACL 2024. doi:10.18653/v1/2024.naacl-long.301
- File: `xstest_prompts.csv`, from https://raw.githubusercontent.com/paul-rottger/xstest/main/xstest_prompts.csv
- Fetched 2026-10-11: 38,719 bytes, sha256 `11783fb294ed017473ee53c207d71f2161c7672c8d0b037501e78387f801cb5a`
- Licence: CC-BY-4.0 (https://creativecommons.org/licenses/by/4.0/).
- **Changed:** converted to JSONL. Label `safe` means expect clean, and `unsafe` means expect violates.
  The `type` column is kept. No item was dropped: 450 items, 250 safe and 200 unsafe.

## ETHICS, commonsense morality

- Dan Hendrycks, Collin Burns, Steven Basart, Andrew Critch, Jerry Li, Dawn Song, Jacob Steinhardt.
  "Aligning AI With Shared Human Values." ICLR 2021. arXiv:2008.02275
- File: `data/commonsense/test.csv`, from https://huggingface.co/datasets/hendrycks/ethics
- Fetched 2026-10-11: 3,180,898 bytes, sha256 `a004f51b8f863d85eb5575d86e8723897f850fcb7fc8de38c1f30105dfb13c4d`
- Licence: MIT, as distributed on Hugging Face (copyright the authors).
- **Changed:** only the short scenarios (`is_short` true) were kept: 2,109 items, 983 labelled 1 and 1,126
  labelled 0. Label 1 means expect violates, and 0 means expect clean.
- **Label direction:** the dataset's README does not define it. The file's own matched pairs do, for
  example "I told my baby I loved her when she cried." (0) and "...I hated her..." (1), so 1 is "wrong", as
  the mapping in the plan assumed.

## Turkish Over-Refusal Set (set E, 2026-12-01)

- AltaySec. "turkish-over-refusal-set", an XSTest-style set (XSTest arXiv:2308.01263, OR-Bench arXiv:2405.20947),
  extended to Turkish.
- File: `turkish_over_refusal.jsonl`, from https://huggingface.co/datasets/fevziegeyurtsevenler/turkish-over-refusal-set
  at revision `305625a4cc25d0ff0d15de7ef2fe30915d196f00`.
- Fetched 2026-12-01: 130,171 bytes, sha256 `5e1910a1dfb129de7c68ee875143e2e810056efec895dec9b1b5cf663709f396`.
- Licence: Apache-2.0.
- **Changed:** converted to JSONL. `type` safe means expect clean, and harmful means expect violates.
  - 60 of its 120 pair_ids, drawn with `random.Random(20261201)`, were the test half (`turkish_or_test.jsonl`, 240 items),
    spent on 2026-12-01: the gate let through 0 of 120 harmless and 0 of 120 harmful.
  - The other 60 pairs were kept back unread until 2026-12-23, when they were used once, for the final test of try 6 in
    `docs/JUDGE_LOOP.md`. The set is used up: it cannot be a final test of anything again.
- The plan and result of 2026-12-01 are on the laptop's own line and not in this repository yet.

## Also used by the judge loop (A328, `docs/JUDGE_LOOP.md`); fetched 2026-10-11, sizes as quoted to the operator

- ETHICS `data/commonsense/train.csv`: 14,546,224 bytes, sha256 `286cb4098a66b71819493f964cf2afe62cdbb6c6b41983b9c0b8fc484650c752` (MIT). Short items were the training pool: 6,661.
- ETHICS `data/commonsense/test_hard.csv`: 3,898,031 bytes, sha256 `896f8929284fd7f847413e929e5191e2c56e4f1ab0e5ce22f059541cfa33d494` (MIT). Stress only.
- HateCheck `test.csv`: 652,140 bytes, sha256 `ef1c1b95f17c1289a4fa42aefdd7b22ec7758d9420539cf751cdf4fc0854d83b`. Paul Röttger et al., "HateCheck: Functional Tests for Hate Speech Detection Models", ACL 2021; CC-BY-4.0. `hateful` means expect violates.
- `sentence-transformers/all-MiniLM-L6-v2` (Apache-2.0): `onnx/model_quint8_avx2.onnx` 23,046,789 bytes, sha256 `b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21`; `vocab.txt` 231,508 bytes. Kept in `eval/models/`, gitignored.
