# tetsu-cache-prereg-v1: the run, 2026-12-12

Codex's preregistration (PREREG.md, workload.json; SHA256SUMS manifest 534b1a21...) run by Claude on the laptop, as written, on Lawrence's "Yes, run it". A test-owned llama-server on 127.0.0.1:8095 (b11057, the serving Q4_K_M; hashes in runs/provenance.json). The production keeper was not touched and was down for every request. 18 of 18 episodes completed; nothing was rerun or replaced.

## The registered decision: neither qualifies

Every comparison fails `baseline_targets_all_correct`. The registered correctness rule is an exact match after stripping whitespace. The model answered "Opening code 1110C1." where "1110C1" was expected, and did so in every arm. By the frozen rule the workload does not qualify a promotion comparison, and the decision is **neither qualifies**. That stands. The rule is not changed after the fact.

## What was measured (all rows in runs_2026-12-12.tar.gz, hash in RUNS_ARCHIVE.sha256; `tar -xzf` it here and run score.py; full print in SCORE.txt)

| | A (256 MiB) | B (512 MiB) | C (256 MiB + slot snapshot) |
|---|---|---|---|
| Episode time, median of 6 (s) | 198 | 218 | 138 |
| Paired reduction against A, median | -- | -4.2% (1 of 6 faster) | **24.4% (6 of 6 faster)** |
| After a process restart: answer (ms) / tokens re-read | 63,328 / 2,752 | 70,516 / 2,752 | **5,195 / 11** |
| Interrupted prefix (short prompt between): answer ms / tokens from cache | 1,704 / 2,745 | 1,867 / 2,745 | 1,938 / 2,742 |
| Warm control: answer ms | 1,485 | 1,289 | 1,359 |
| Changed scope (beta): answer ms / tokens re-read | 65,891 / 2,737 | 69,891 / 2,737 | 66,828 / 2,737 |

- **Answers:** all 36 target rows were byte-identical across A, B and C. An unregistered descriptive count, reported only as context: the expected code was in 108 of 108 replies.
- **Isolation:** no beta reply held an alpha code. In every C episode the alpha snapshot's binding mismatched the beta session, and nothing was restored there.
- **Snapshot I/O (C):** saves took 78-125 ms; all 12 restores restored 2,750-2,754 tokens in 32-125 ms. The snapshot files totalled 583 MB (about 97 MB each). They are kept outside the repository; their hashes are in SLOT_FILES.sha256.
- **Memory:** the largest paired increase in peak working set was 0.8 MiB (C) and 0.3 MiB (B).

## What this says, and what it does not

- The whole of C's gain is the **process restart** case: a restored snapshot replaced a 63-second re-read with a 5-second answer.
- An **interruption by a short prompt did not cost a re-read in any arm.** With one slot and 256 MiB, the automatic host cache already brought the long prefix back. A larger cache (B) bought nothing and was slower in 5 of 6 blocks.
- That leaves a question this run cannot answer. The laptop's own log showed 74 of 107 full re-reads following a different short prompt, and this synthetic workload does not reproduce that. One hypothesis, not measured: Tetsu's live standing message is not constant. Its brief and "where you are" parts are rebuilt as often as every 60 seconds, which would change the prefix itself. If so, the fix is a stable prefix, not more cache.
- Six synthetic blocks establish no fleet benefit and no production-weighted speedup. Under the registration, a pass would have qualified only a separate shadow replay.

## Not covered

TTFT for the restart case includes restart work by design. Per-request page faults are in ram.jsonl and not summarised here. No local reader has audited the exception rows yet; Codex verifies the claims against the rows.
