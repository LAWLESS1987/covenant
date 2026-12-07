# Healing review — proposed tombstones and repair evidence

Status: **review packet, not adopted**. Base: `LAWLESS1987/covenant` commit `d8cf3ecf8ed5f1ceb09afce49542f99b9692d502`.

These are proposed local review IDs, not allocated Covenant A-numbers or entries in the official `docs/RETRACTED.json`. `as-written/` holds the original relevant function excerpts, with small fixture imports. `repaired/` holds proposed changes. The pinned Git blobs in `prepare_repair.py` preserve the full original source identities. The same independent assertions are run against both versions. Evidence is stored per case in `regression-results.jsonl`. No Git branch, commit, merge, deployment, or live node modification was made. The complete repository suite and official R1 tombstone probes have not run.

## HEAL-REVIEW-01 — cooldown write did not actually gate revival

Source: `covenant_watchdog_guard.py:206–211,294–302` at the pinned base.

As-written claim (module documentation, lines 27–29): “one attempt per COOLDOWN_S, recorded in logs/guard_state.json BEFORE the attempt, so even a guard that dies mid-spawn cannot retry hot.”

Observed defect: `write_state` swallowed `OSError`; `main` then called `revive`. When the target cooldown path was a directory, the original fixture returned success and invoked the fake spawn without a saved cooldown. Repair: write to a same-directory temporary file, flush and fsync it, replace the state atomically, and refuse revival on `OSError`. Pending failed write files are not silently removed. The repaired fixture held on the write failure and preserved successful spawn after persistence.

Guard: `guard_write_failure`, `guard_persist_before_spawn` in `verify_repairs.py`.

Cost and uncertainty: write failure now delays recovery; power-loss persistence of the directory entry, concurrent invocations, malformed state reads, and live process readiness are not established by this patch. A reported spawn is not proof of successful recovery. Independent reviewer must check these separately.

## HEAL-REVIEW-02 — status failure reported as recovery

Source: `linux/tower_service.sh:137–170` at the pinned base.

As-written claim (lines 23–25): “A line ending \"DOWN\" is a miss; anything else is an answer and clears the count.”

Observed defect: nonzero launcher exit and empty output both reset the miss count and announced recovery. An ambiguous output with an UP line and DOWN line triggered stop/start in the fixture. Repair: require a successful status exit and one recognized status line. Treat failure, empty output and ambiguous output as UNKNOWN, leaving miss/cooldown state unchanged and returning nonzero. An explicit DOWN retains the existing three-miss and cooldown rules; a recognized height reply clears misses.

Guard: `tower_error`, `tower_empty`, `tower_ambiguous`, `tower_up`, `tower_down`.

Cost and uncertainty: malformed status output now suppresses automatic action rather than guessing. This is a text-format contract, not a cryptographic identity or a complete readiness check. An UNKNOWN between explicit misses leaves previous evidence intact; this choice requires review if the policy requires uninterrupted consecutive misses. Restart outcome, failed stop/start, persistence of restart attempts before invocation, invalid state-file handling, and real systemd behavior are separate outstanding checks.

## HEAL-REVIEW-03 — improvement digest counted without a queue receipt

Source: `covenant_improve.py:522–534,566–573` and `covenant_contact.py:122–147` at the pinned base.

As-written report (line 571): “improve: weekly digest emitted (%d of %d backlog-ready)”.

Observed defect: `covenant_contact.say(body)` omitted the required `why` argument. The resulting TypeError was caught but the caller still incremented `digest_emitted`. Repair: supply `why`, require a contact row with an ID, and only count a digest when the callback returns explicit True. Distinguish queued from received. A refusal or exception leaves the proposal in the backlog, with an explicit nonqueued report.

Guard: `digest_accept`, `digest_refuse`, `digest_exception`. All three use the actual contact function signature in an offline fake, not the live API. Existing IM3 test fixtures that returned None are adapted in the proposed full-source diff to return True after their simulated queue write; existing assertions are unchanged and the pinned original remains available. That fixture adaptation must be reviewed under Covenant's as-written/tombstone practice before adopting it.

Cost and uncertainty: this changes the injected callback acknowledgement contract. The current nightly collector only digests the current extraction batch; persistence/retry of undelivered or off-day proposals and truncation in the contact API remain open. A contact row is queue acknowledgement, not proof that any person saw the digest.

## Before any adoption

1. Recheck the current branch and record/tombstones for recurrence; preserve an actual as-written Git branch and allocate official IDs under the standing method.
2. Apply the proposed diff only to a separate checkout of the exact pinned source. Register the independent checks in the standard suite, preserve the old IM3 fixture, and drive R1 red/green where claim text is retired. Exercise all affected consumers; run full Linux and Windows suites and the normal pre-push guard. Do not hand-edit generated indexes or manifests.
3. Keep the review record, per-case results, failures, and later corrections together. No merge, live restart, or change to gate or signing authority is implied.
