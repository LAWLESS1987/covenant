# For every agent working in this repository (Codex and others)

CLAUDE.md is this repository's standing method, and it binds every agent, not only Claude. Read it before
any change. The parts most often missed (from a review of agent work on 2026-12-04):

- **Never move a check to make it pass.** When a check goes red, decide whether the code or the check is
  wrong. A check that was wrong is still not edited in place: it gets an as-written branch
  (`<name>-as-written-<date>`), a tombstone in `docs/RETRACTED.json` (verbatim wording, a narrow pattern),
  the tombstone driven both ways with `test_r1_retracted.py` (a probe without the id turns it red; retiring
  the probe to `.trash/` restores green), and the corrected check beside it. Example:
  IM5-8-LIVE-WHOLE-TREE-2026-12-04.
- **A number in a document needs its data beside it.** Commit the per-item results, the script and its
  output (e.g. `eval/outside/results/<date>-<name>/`) and list result `.jsonl` files in `INPUT_LEDGERS` in
  `verify_bundle.py`.
- **When you change a function, reread what describes it** (comments, docstrings, headers, docs). Prefer
  adding a new version beside the old one over rewriting in place.
- **Never remove a feature in passing.** Ask the operator first.
- **Nothing is deleted.** Retire to `.trash/` with a record of who and why.
- **Search the record first:** `python tools/lookback_index.py find WORD...`, `docs/RETRACTED.json`,
  `docs/KNOWN_ISSUES.md`.
- **Generated files are not hand-edited:** `MANIFEST.sha256` (the pre-commit hook), `docs/LOOKBACK_INDEX.md`
  and `docs/CORRECTIONS.md` (`tools/lookback_index.py --write`, `tools/corrections_index.py --write`).
- **A new test is registered in `covenant_one.py` SUITES and prints `n/n passed`.**
- **No network addresses of the private mesh and no device names in any file;** the pre-push guard refuses
  them.
