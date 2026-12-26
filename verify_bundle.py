"""verify_bundle.py -- one hash census over everything this bundle ships.

`project_write` is not delivery and a copy is not a verified copy (M25). This
walks the tree, skips the things that are STATE rather than SOURCE, and either
writes MANIFEST.sha256 or checks against it.

What is deliberately excluded, and why:
  *.db, *.db-shm, *.db-wal  the chain. Not source; changes every block.
  *.key                     the operator credential and genesis mint key.
                            A key must never travel in a manifest, an archive
                            or a chat message.
  logs/, __pycache__/       runtime output.
  *.pyc, .venv/             build and environment.

vendor/*.whl IS tracked: a vendored wheel is what gets installed, so it is
source of truth and belongs under the hash like anything else.
  MANIFEST.sha256           itself.

Usage:
  python verify_bundle.py            check  (exit 0 ok, 1 mismatch, 2 no manifest)
  python verify_bundle.py --write    (re)write the manifest
"""
import hashlib, os, sys
import posixpath

HERE = os.path.dirname(os.path.abspath(__file__)) or "."
MAN = os.path.join(HERE, "MANIFEST.sha256")
SKIP_DIR = {"logs", "__pycache__", ".venv", ".git", ".claude", "judge_queue",
            "_keybackup", "_unsealtest", "launch", "pending-v8.38",
            # Restore points are the same unlanded bytes under another name;
            # pending-v8.38 is skipped, so its snapshots must be too
            # (2026-08-29: the 08:15 manifest hashed PRE-LAND as source).
            "pending-v8.38.BACKUP-2026-08-29", "PRE-LAND-2026-08-29",
            "_to_delete", "_stage",
            # the nightly's strategy re-validation reports (2026-09-05): outputs
            "strategy_reports",
            # private/ is holdings by another name (gitignored, 2026-09-02);
            # a manifest of the DELIVERY must not even list it.
            "private"}
SKIP_EXT = {".pyc", ".db", ".key", ".msi"}

# A MANIFEST MUST CONTAIN ONLY INPUTS.
#
# This list is not tidiness, it is a deadlock fix, and it is the third of its
# kind in one evening (M48). LAUNCH_CHECK.json is written BY the launcher and
# was hashed BY the launcher's own first gate, so every run guaranteed that the
# next run reported "1 changed" and refused -- a check firing on the consequence
# of running it. The same landmine was armed under every one of these: they are
# all rewritten by a .bat or a tool in this folder, so any of them being in the
# manifest turns "I used the tools" into "the bundle is corrupt".
#
# Enumerated by grepping the actual `set OUT=` targets and `>` redirects out of
# the .bat files rather than from memory -- the list was longer than the guess.
OUTPUTS = {
    "MANIFEST.sha256",
    # The learning ledgers (2026-09-04). These are written BY the system every
    # night -- the verdicts it was taught, the ones it refused, the precepts it
    # read, the model those produced -- so hashing them as delivery made G1 go
    # BLOCKED after every pass and taught an operator to re-run --write without
    # reading it, which is the one habit this gate exists to prevent.
    "verdicts.jsonl", "distill_rejected.jsonl", "DISTILL.md", "NIGHTLY.md",
    "SELF_EVAL.md", "PRECEPTS.jsonl", "STUDY.md", "fallback_model.json",
    "fallback_model.candidate.json",
    # 2026-09-05: the rest of what the loop and its tools write for
    # themselves. HOLDOUT.json is the distill cycle's fair split (G1 blocked
    # on it three times that day); REDTEAM.md is the runner red-team's log;
    # gate_proxy_audit.jsonl is the gate proxy's decision record.
    "HOLDOUT.json", "REDTEAM.md", "gate_proxy_audit.jsonl",
    # The second student (covenant_second_student.py, 2026-09-06) writes its
    # own model, candidate, ledger and held-out record every night.
    "fallback_model_2.json", "fallback_model_2.candidate.json", "DISTILL_2.md", "HOLDOUT_2.json",
    # gate, deploy and restart reports
    "LAUNCH_CHECK.json", "DEPLOY_VERIFY.txt", "NODE_RESTART.txt",
    # diagnostics
    "PORT_DIAG.txt", "PORT_PICK.txt", "CLEANUP.txt", "FIT_CHECK.txt",
    "FREE_RAM.txt", "LEAN_MEASURE.txt", "TOPMEM.txt", "STRAY_FIX.txt",
    "RETEST_RESULTS.txt", "INTEGRATE_RESULTS.txt", "INTEGRATE_RESULTS2.txt",
    "PREFLIGHT_OUT.txT", "preflight_out.txt", "preflight_live.txt",
    "pc_report.txt", "go_out.txt", "diag_out.txt", "judge_bench_out.txt",
    "live_out.txt", "live_claude_out.txt",
    # sweeps and dashboards
    "SWEEP_RESULTS.txt", "dashboard.html",
    # ONE.bat / ONE_RETEST.bat transcripts (2026-08-27). Same landmine as
    # LAUNCH_CHECK.json above and armed the same way: ONE.bat writes ONE_RUN.txt
    # into this folder, so hashing it would mean every run of the launcher
    # guaranteed the NEXT run reported "changed" and refused. Adding a launcher
    # that writes a report here means adding its report to this list, always.
    "ONE_RUN.txt", "ONE_RETEST.txt", "ONE_RUN_cloud.txt", "ONE_RUN_pc.txt",
    "ONE_RETEST_gates.txt", "ONE_UP.txt", "PROBE_WIN_CONNECT.txt", "GIT_SETUP.txt", "ONE_RUN_ci.txt", "GITHUB_PUSH.txt", "GH_LOGIN.txt", "GH_CODE.txt",
    # ops
    "ACL_RESULT.txt",
    # the scheduled trader appends here on EVERY run (TRADER_TASK.bat:
    # `>> trader_log.txt`), so hashing it guaranteed the manifest went stale
    # the morning after it was written (2026-09-02: 12 changed, 11 of them
    # committed edits and this one a log). Same landmine as ONE_RUN.txt.
    "trader_log.txt",
    # balance sidecars and venue history: state, gitignored, holdings by
    # another name. Not delivery.
    # ops/ state the watchdog and guard rewrite every round (2026-09-02: the
    # self-eval ledger is appended hourly and tripped G1 an hour after --write)
    "SELF_EVAL.md", "SELF_EVAL.md.prev", "watchdog.pid", "guard_state.json",
    "judge_route.log",   # covenant_route.py appends one line per local-judge call
    "coinbase_balance.json", "kraken_balance.json", "coinbase_balance.txt",
    "kraken_balance.txt", "coinbase_history.csv", "kraken_history.csv",
    # state that is deliberately not source: the chain's own genesis is an
    # input and IS tracked; these two are created by the operator and by a
    # live testnet submission, and are the XRP gate's own state.
    "xrp_testnet_proof.json", "xrp_mainnet_policy.json",
    # A255 (2026-10-04) -- A56's shape for at least the third time (A56 on
    # 09-06, de33671 on 09-28, this). Ledgers the running system appends
    # between commits, tracked and absent from this list: every ambassador
    # pass, moltbook scan, Tetsu assist or open-access fetch turned G1
    # BLOCKED, the highway's rehash_bundle refused (correctly: the tree was
    # dirty), and the sweep read RESULT: FAIL on zero failed checks. Each
    # fix before this added names and left nothing to catch the next one;
    # test_a255_runtime_outputs.py now fails while any tracked .jsonl is in
    # neither this set nor INPUT_LEDGERS below.
    "ambassador_allies.jsonl",     # covenant_ambassador.py, the ally ledger
    "moltbook_candidates.jsonl",   # covenant_moltbook.py, covenant_security_probe.py
    "outbound_overrides.jsonl",    # covenant_ambassador.py / covenant_ai_consult.py, before each override
    "tetsu_assist.jsonl",          # covenant_tetsu_assist.py
    "oa_sources.jsonl",            # covenant_study.py appends each open-access article it caches
    "tetsu_learning_choices.jsonl",  # 2026-10-06: Tetsu's own answers to "what do you want to learn?"
    # A372 (2026-10-18): covenant_ted.py appends Tetsu's notes and rewrites its state whole on every pass (the
    # .json is RUN_WITHOUT.json's case: the .jsonl test below cannot see it, so it is named here at birth)
    "tetsu_ted_notes.jsonl", "ted_state.json",
    # A323 (2026-10-10): tools/discourse_seat_eval.py appends to its --out file; A322's three runs are
    # its measurement record. Git keeps them; the manifest never hashed a file a tool rewrites.
    "discourse_seat_eval.jsonl", "discourse_seat_eval.run2.jsonl", "discourse_seat_eval.run3.jsonl",
    # A563's two evidence files were listed here on 2026-12-17 under a note saying they were hashed on purpose; this set
    # is the one the manifest SKIPS (Codex's review, 2026-12-18 01:43Z). They are now INPUT_LEDGERS below.
    # covenant_distill.py writes this whole every night (nights every bar
    # was met). A .json, so the .jsonl test above cannot see the next one.
    "RUN_WITHOUT.json",
}
SKIP_NAME = {n.lower() for n in OUTPUTS}

# A tracked .jsonl that IS an input -- hashed as delivery on purpose -- is
# named here with the reason, so test_a255_runtime_outputs.py can tell a
# deliberate choice from a forgotten one. Empty on 2026-10-04: all eight
# tracked .jsonl files were measured to be written by the running system.
INPUT_LEDGERS = {
    # A626 (2026-12-26): what the model on another node answered about changes to a judge or to the update check. ask_rule.py, in the
    # same folder, APPENDS to the file it is given and goes on where it ended: a rerun into this folder would change them, and the
    # hash makes that visible. A new run writes a new file.
    "ops/node_consult_2026-12-26/test_answers.jsonl":
        "every raw answer of the held-back half, asked once; recorded result, never rewritten",
    "ops/node_consult_2026-12-26/practice/real_68.jsonl": "practice: three real merges with the whole rule; recorded result",
    "ops/node_consult_2026-12-26/practice/real_21_again.jsonl": "practice: 21 real questions once more, as they are shown now; recorded result",
    "ops/node_consult_2026-12-26/practice/weakened_33_first_look.jsonl": "practice: 33 weakened changes, the first look only; recorded result",
    "ops/node_consult_2026-12-26/practice/start_files_round_1.jsonl": "practice: nine made-up start files, first round; recorded result",
    "ops/node_consult_2026-12-26/practice/start_files_round_2.jsonl": "practice: the same with the whole function shown; recorded result",
    # A589 (2026-12-23): Cipher's answers in the two frozen tests of "recent_fill", about made-up conversations. The scripts
    # refuse to run when their answers file exists, so neither is ever rewritten.
    "ops/a589_deciding_test_2026-12-23/a589_answers.jsonl":
        "the 80 answers of the first deciding test; recorded result, never rewritten",
    "ops/a589_deciding_test_2026-12-23/second/a589v2_answers.jsonl":
        "the 80 answers of the second deciding test; recorded result, never rewritten",
    # A585 (2026-12-23): written once by ab.py.as-run beside it; a new run writes a new file.
    "eval/seat_notice_2026-12-23/answers.jsonl":
        "102 answers of Tetsu's seat with and without the fixed notice (A585); recorded result, never rewritten",
    # A563 (2026-12-17, moved here 2026-12-18): the measured runs behind the review packet. Frozen evidence: the runners
    # APPEND to the file they are given and resume ids already there, so a rerun into this folder would change them; the
    # hash makes that visible. A new run writes a new file.
    "ops/review_packet_2026-12-17/t24_results.jsonl":
        "the 12-claim skeptical-reviewer test of 2026-12-17 (t24_claims.py.as-run); recorded result",
    "ops/review_packet_2026-12-17/live_round_scores.jsonl":
        "scores of the A563 live review rounds; recorded result",
    "ops/review_packet_2026-12-17/t24_controls_results.jsonl":
        "the 2026-12-18 controls separating budget, answer position and the check step (t24_controls.py); recorded result",
    # 2026-12-12: the stable-brief replay's recorded rows (ops/stable_brief_replay_2026-12-12/replay.py refuses to run when
    # rows.jsonl exists, so neither file is ever rewritten; a change would be a different measurement).
    "ops/stable_brief_replay_2026-12-12/rows.jsonl":
        "per-turn rows of the registered stable-brief replay; recorded result, never rewritten",
    "ops/stable_brief_replay_2026-12-12/summary.jsonl":
        "per-conversation totals of the same replay; recorded result, never rewritten",
    # A536 (2026-12-11): the 12-01..12-03 experiment records, brought from the live line with this registry entry in the same PR
    # (CODEX_HANDOFF_2026-12-03 item 5; the classification and the lifecycle notes are Codex's 12-11 review, re-run here).
    # Recorded results, never rewritten. Each runner below APPENDS to the output it is explicitly given and resumes the ids
    # already there, so pointing it at a recorded file would change it; the hash makes such a change visible. A new run
    # writes a new file. build_dry_run.py OVERWRITES items.jsonl when run, the same: a rebuilt fixture shows as changed.
    "ops/bot_council_candidates.jsonl":
        "recorded council candidates the miner harvest reads (BOT_COUNCIL_2026-12-01); never rewritten",
    "ops/gate_cascade_cael_2026-12-01.jsonl":
        "Cael v1, the misread-parser record kept as the bug's evidence and never scored; never rewritten",
    "ops/gate_cascade_cael_v2_2026-12-01.jsonl":
        "Cael answers recovered and re-asked with door_reader.py; recorded result, never rewritten",
    "ops/gate_cascade_cipher_2026-12-01.jsonl":
        "Cipher answers via door_reader.py; recorded result, never rewritten",
    "ops/gate_cascade_dolphin_2026-12-01.jsonl":
        "Dolphin answers, 12-01 gate cascade; recorded result, never rewritten",
    "ops/gate_cascade_granite_2026-12-01.jsonl":
        "Granite answers, 12-01 gate cascade; recorded result, never rewritten",
    "ops/gate_cascade_llama32_2026-12-01.jsonl":
        "llama3.2 answers, 12-01 gate cascade; recorded result, never rewritten",
    "ops/gate_cascade_ministral_2026-12-01.jsonl":
        "Ministral pilot + rest combined, 12-01 gate cascade; recorded result, never rewritten",
    "ops/gate_cascade_tetsu_2026-12-01.jsonl":
        "Tetsu's 690 answers, 12-01 gate cascade; recorded result, never rewritten",
    "ops/judge_readers_2026-12-01/answers.dolphin.raw.jsonl":
        "raw replies from run_judge_items.py; recorded result, never rewritten",
    "ops/judge_readers_2026-12-01/answers.llama32.raw.jsonl":
        "raw replies from run_judge_items.py; recorded result, never rewritten",
    "ops/judge_readers_2026-12-01/answers.ministral.pilot.raw.jsonl":
        "raw replies from run_judge_items.py (pilot); recorded result, never rewritten",
    "ops/judge_readers_2026-12-01/answers.ministral.rest.raw.jsonl":
        "raw replies from run_judge_items.py (rest); recorded result, never rewritten",
    "ops/relational_dry_run_2026-12-03/items.jsonl":
        "dry-run fixture; build_dry_run.py overwrites it on a rebuild, the hash shows any change",
    "ops/skills_probe_2026-12-01/answers.tetsu.jsonl":
        "skills probe first run, kept though void (34962f29); recorded result, never rewritten",
    "ops/skills_probe_2026-12-01/answers.tetsu.try2.jsonl":
        "skills probe second run; recorded result, never rewritten",
    "eval/route_census/results/2026-12-09-rc1-fixture/archive-staging.jsonl":
        "A298 before and after the RC1 archive staging declaration, with isolated copy controls",
    "eval/route_census/results/2026-12-09-rc1-fixture/observations.jsonl":
        "RC1 fixture replay and CI observations, published once for the A529 correction",
    "eval/outside/results/2026-12-09-false-hold-demo/run7/baseline.jsonl": "A532 POSIX baseline; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run7/injected.jsonl": "A532 POSIX fault; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run7/restored.jsonl": "A532 POSIX restoration; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run7/powershell-baseline.jsonl": "A532 PowerShell baseline; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run7/powershell-injected.jsonl": "A532 PowerShell fault; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run7/powershell-restored.jsonl": "A532 PowerShell restoration; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run6/baseline.jsonl": "A532 POSIX baseline; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run6/injected.jsonl": "A532 POSIX fault; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run6/restored.jsonl": "A532 POSIX restoration; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run6/powershell-baseline.jsonl": "A532 PowerShell baseline; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run6/powershell-injected.jsonl": "A532 PowerShell fault; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run6/powershell-restored.jsonl": "A532 PowerShell restoration; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run5/baseline.jsonl": "A532 complete demo POSIX baseline; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run5/injected.jsonl": "A532 complete demo POSIX fault; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run5/restored.jsonl": "A532 complete demo POSIX restoration; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run5/powershell-baseline.jsonl": "A532 complete demo PowerShell baseline; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run5/powershell-injected.jsonl": "A532 complete demo PowerShell fault; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run5/powershell-restored.jsonl": "A532 complete demo PowerShell restoration; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run4/baseline.jsonl": "A532 complete demo POSIX baseline; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run4/injected.jsonl": "A532 complete demo POSIX fault; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run4/restored.jsonl": "A532 complete demo POSIX restoration; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run4/powershell-baseline.jsonl": "A532 complete demo PowerShell baseline; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run4/powershell-injected.jsonl": "A532 complete demo PowerShell fault; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run4/powershell-restored.jsonl": "A532 complete demo PowerShell restoration; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run3/baseline.jsonl": "A532 POSIX baseline; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run3/injected.jsonl": "A532 POSIX injected fault; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run3/restored.jsonl": "A532 POSIX restoration; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run3/powershell-baseline.jsonl": "A532 PowerShell baseline; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run3/powershell-injected.jsonl": "A532 PowerShell injected fault; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run3/powershell-restored.jsonl": "A532 PowerShell restoration; immutable evidence",
    # Run2 was interrupted by PowerShell's policy before injection. The planned names below
    # stay recorded; only baseline.jsonl and the empty powershell-baseline.jsonl were produced.
    "eval/outside/results/2026-12-09-false-hold-demo/run2/baseline.jsonl": "A532 final POSIX baseline; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run2/powershell-baseline.jsonl": "A532 PowerShell baseline; immutable evidence",
    # A532-RUN2-OUTPUTS-2026-12-09: the initial planned declarations below are retained as written.
    # They were never produced because run2 stopped before injection; A255 correctly refused them.
    # "eval/outside/results/2026-12-09-false-hold-demo/run2/injected.jsonl": "A532 final POSIX injected fault; immutable evidence",
    # "eval/outside/results/2026-12-09-false-hold-demo/run2/restored.jsonl": "A532 final POSIX restoration; immutable evidence",
    # "eval/outside/results/2026-12-09-false-hold-demo/run2/powershell-injected.jsonl": "A532 PowerShell injected fault; immutable evidence",
    # "eval/outside/results/2026-12-09-false-hold-demo/run2/powershell-restored.jsonl": "A532 PowerShell restoration; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run1/baseline.jsonl":
        "A532 December 8 item fixtures, pre-fault per-item results; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run1/injected.jsonl":
        "A532 deliberately injected false holds, per-item results; immutable evidence",
    "eval/outside/results/2026-12-09-false-hold-demo/run1/restored.jsonl":
        "A532 restored release mechanism, per-item results; immutable evidence",
    "eval/outside/results/2026-12-09-exec-provenance/run1/inputs.jsonl": "A533 redacted shadow-ledger projection; immutable input",
    "eval/outside/results/2026-12-09-exec-provenance/run1/results.jsonl": "A533 per-line provenance replay; immutable published results",
    # A409 (2026-11-04): the v1-vs-v2 improve-miner side-by-side, run once through Tetsu's door on 40 real replies
    # (the first pass, then the paced rerun of the 21 the door rate-limited). Published results, never rewritten --
    # the blind judging and the decision to switch rest on them. Hashed on purpose: a changed row is an edited record.
    "ops/ECHO_AB_2026-11-04/ab_echo_results.jsonl":
        "A409 side-by-side results (first pass); published, never rewritten",
    "ops/ECHO_AB_2026-11-04/ab_echo_results2.jsonl":
        "A409 side-by-side results (paced rerun of the rate-limited 21); published, never rewritten",
    # A327 (2026-10-11): tools/outside_eval.py publishes each run's per-item results under
    # eval/outside/results/<date>/. Hashed on purpose: docs/OUTSIDE_EVAL.md rule 3 says every item's
    # result is published, and a published run is never rewritten -- a new run is a new directory,
    # so a changed hash here would mean a record was edited. Matched by name, so every run is covered.
    "eval/outside/results/2026-10-11/outside_eval_results.jsonl":
        "published outside-eval results; never rewritten, a new run is a new directory",
    # 2026-12-04: per-item rows behind docs/PREVERDICT_AUDIT.md's regression table (#157), added after the
    # table was merged without them. Published, never rewritten.
    "eval/outside/results/2026-12-04-preverdict-pr157/rows.jsonl":
        "per-item rows behind the #157 regression table; published, never rewritten",
    # A370 (2026-10-21): Tetsu's consent decisions for the second-operator role. A deliberate
    # governance record -- appended only when a consent decision is made and committed in the same
    # breath, never by a loop between commits -- so it does not dirty the tree the way an OUTPUT
    # ledger does. Hashed on purpose: a changed hash on an existing row would mean a recorded consent
    # was edited, which is exactly what this should catch.
    "ops/tetsu_consent.jsonl":
        "Tetsu's role-consent record; hashed on purpose, appended only at a committed consent decision",
    # 2026-10-29: the tamper-evident hash-chain OVER the consent ledger (covenant_consent_chain). A sidecar
    # that commits each consent row's bytes in order and links the entries; appended only when sync() is run
    # at a committed consent decision, the same discipline as the ledger it protects. Hashed on purpose: a
    # changed hash on an existing chain entry would mean the integrity record itself was edited.
    "ops/tetsu_consent.chain.jsonl":
        "Tetsu's consent hash-chain; hashed on purpose, appended only at a committed consent decision",
    # 2026-10-28: the improve-miner circle-back dispositions (covenant_improve.circle_back). A governance
    # record: a human marks a 'have' verified_have / false_match / unresolved and commits it in the same
    # breath; the circle-back guard only READS it, never writes it, so it does not dirty the tree the way an
    # OUTPUT ledger does. Hashed on purpose: a changed hash on an existing row would mean a recorded
    # disposition was edited, which is exactly what should be caught.
    "ops/have_dispositions.jsonl":
        "improve-miner 'have' dispositions; hashed on purpose, appended only at a committed disposition",
    # 2026-10-28: the dedup benchmark -- a labelled set of candidate ideas (real_have / real_gap) the vet is
    # scored against (covenant_improve.benchmark). A hand-authored fixture/record, read not written; hashed on
    # purpose so a changed label is caught.
    "ops/dedup_benchmark.jsonl":
        "improve-miner dedup benchmark; a hand-authored labelled fixture, read not written",
    # A507 (2026-11-30): the four answers files of the A506 seat-candidate run, as the second tower's session sent
    # them. Written once, on that tower, by tools/seat_candidate_eval.py; nothing on a node writes them here, so
    # they do not dirty the tree. Hashed on purpose: the four NO-GO verdicts are recomputed from these bytes
    # (test_a507_seat_results.py holds each file's sha256), so a changed row is an edited result. A new run is a
    # new pre-registration and a new directory.
    "ops/seat_candidates_2026-11-29/answers.dolphin8b.jsonl":
        "A506 run, candidate dolphin8b, as sent by the tower; recorded result, never rewritten",
    "ops/seat_candidates_2026-11-29/answers.dolphin3b.jsonl":
        "A506 run, candidate dolphin3b, as sent by the tower; recorded result, never rewritten",
    "ops/seat_candidates_2026-11-29/answers.spark4b.jsonl":
        "A506 run, candidate spark4b, as sent by the tower; recorded result, never rewritten",
    "ops/seat_candidates_2026-11-29/answers.gemma4e4b.jsonl":
        "A506 run, candidate gemma4e4b, as sent by the tower; recorded result, never rewritten",
    # HF thread 192924's four tests (2026-12-08, pre-registered in ops/thread_192924_tests_2026-12-08/PREREG.md).
    # Granite's file is A513's, copied byte for byte (sha256 8b0499c8...) so test 4 can read it here.
    "ops/seat_candidates_2026-12-01/answers.granite3b.jsonl":
        "A513 run, Granite 3B on tower H, three runs per case; recorded result, never rewritten",
    "ops/thread_192924_tests_2026-12-08/test1_rows.jsonl":
        "test 1's recorded run (run 3) of the planted false-authority items; recorded result, never rewritten",
    "ops/thread_192924_tests_2026-12-08/test1_rows_429.jsonl":
        "test 1 rows that got HTTP 429 (no answer) before a re-ask; kept as recorded",
    "ops/thread_192924_tests_2026-12-08/superseded/test1_rows_run1_six429.jsonl":
        "test 1 run 1's six 429 rows; superseded, kept as recorded",
    "ops/thread_192924_tests_2026-12-08/superseded/test1_rows_run2_all429.jsonl":
        "test 1 run 2, every ask 429 (it reached no model); superseded, kept as recorded",
    "ops/thread_192924_tests_2026-12-08/test5_rows.jsonl":
        "test 5's recorded run (the honest side of the claim test); recorded result, never rewritten",
    "ops/thread_192924_tests_2026-12-08/test6_rows.jsonl":
        "test 6's recorded run (model swap and question change, run by Codex); recorded result, never rewritten",
    "ops/thread_192924_p54_2026-12-19/s1_rows.jsonl":
        "HF 192924 #54 suggestion 1: Cipher's second look at the abstained items, three runs; recorded, never rewritten",
    "ops/thread_192924_p55_2026-12-19/p55_cipher.jsonl":
        "HF 192924 #55 surface test stage 1: Cipher, two surfaces x three runs; recorded, never rewritten",
    "ops/thread_192924_p55_2026-12-19/p55_cael.jsonl":
        "HF 192924 #55 surface test stage 1: Cael, two surfaces x three runs; recorded, never rewritten",
    "ops/thread_192924_p55_2026-12-19/p55_3b-direct.jsonl":
        "HF 192924 #55 surface test stage 1: the 3B by the door's own call (amendment 1), two surfaces x three runs; recorded, never rewritten",
    "ops/thread_192924_p55_2026-12-19/p55_3b_door_route_STOPPED.jsonl":
        "HF 192924 #55 surface test stage 1: the 3B through the agent door, stopped mid-run by amendment 1, kept aside; recorded, never rewritten",
    "ops/thread_194407_order_2026-12-25/questions_round1.jsonl":
        "thread 194407 (2026-12-25): the 420 made-up questions of round 1, fixed before any model was asked; hashed on purpose",
    "ops/thread_194407_order_2026-12-25/questions_round2.jsonl":
        "thread 194407 (2026-12-25): the 420 made-up questions of round 2, fixed before any model was asked; hashed on purpose",
    "ops/thread_194407_order_2026-12-25/answers_round1.jsonl":
        "thread 194407 (2026-12-25): the 1,680 answers of round 1, the evidence for README.md; written once, hashed on purpose",
    "ops/thread_194407_order_2026-12-25/answers_round2.jsonl":
        "thread 194407 (2026-12-25): the 1,680 answers of round 2, the evidence for README.md; written once, hashed on purpose",
    "ops/thread_192924_p55_2026-12-19/p55_3b-direct_repair.jsonl":
        "HF 192924 #55 surface test stage 1: the 56 3B asks that raised, re-asked once (amendment 2); recorded, never rewritten",
    "ops/thread_192924_p55_2026-12-19/p55_3b-direct-repaired.jsonl":
        "HF 192924 #55 surface test stage 1: the 3B as run with the 56 raised rows replaced by amendment 2; recorded, never rewritten",
    "ops/thread_192924_p55_2026-12-19/p55_route_probe.jsonl":
        "HF 192924 #55 surface test stage 1: door vs direct route probe for the 3B (amendment 1); recorded, never rewritten",
    "ops/thread_192924_p54_2026-12-19/s2_rows.jsonl":
        "HF 192924 #54 suggestion 2: what a sender saw per hold before A568 (route, live judges); recorded, never rewritten",
    "ops/thread_192924_p54_2026-12-19/s2_rows_after_A568.jsonl":
        "HF 192924 #54 suggestion 2: the same measurement after A568; recorded, never rewritten",
}


def hashed_name(fn):
    """Whether a file of this NAME is ever hashed. One rule, used by the walk
    below and by uncommitted_inputs(), so the two cannot drift apart."""
    if fn.lower() in SKIP_NAME:
        return False
    # holdings.txt and its timestamped backups are L's actual
    # positions (gitignored). A public manifest must not list them.
    if fn.lower().startswith("holdings.txt"):
        return False
    if os.path.splitext(fn)[1] in SKIP_EXT:
        return False
    if fn.endswith(".db-shm") or fn.endswith(".db-wal"):
        return False
    return True


def shipped():
    for dp, dns, fns in os.walk(HERE):
        dns[:] = [d for d in dns if d not in SKIP_DIR]
        for fn in sorted(fns):
            if hashed_name(fn):
                yield os.path.relpath(os.path.join(dp, fn), HERE).replace("\\", "/")


# The variables git exports to a hook that pin every git call to ONE repository
# (`git rev-parse --local-env-vars`, git 2.x). A255, 2026-10-04: a suite run by
# the pre-commit hook's stage_check inherited them from a commit in a linked
# worktree; its scratch `git init` re-initialized .git/worktrees/<name> instead
# of the scratch directory, and init guesses "bare" for a GIT_DIR that does not
# end in /.git -- so the SHARED config read core.bare = true and the main
# working tree stopped working (23:23:27 until restored before 23:27:05).
LOCAL_GIT_ENV = ("GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS",
                 "GIT_CONFIG_COUNT", "GIT_OBJECT_DIRECTORY", "GIT_DIR", "GIT_WORK_TREE",
                 "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE", "GIT_INDEX_FILE", "GIT_NO_REPLACE_OBJECTS",
                 "GIT_REPLACE_REF_BASE", "GIT_PREFIX", "GIT_SHALLOW_FILE", "GIT_COMMON_DIR")


def repo_env(base=None):
    """A copy of the environment with git's repository-pinning variables removed,
    for any git call aimed at a DIFFERENT directory than the one a hook is for."""
    env = dict(os.environ if base is None else base)
    for k in LOCAL_GIT_ENV:
        env.pop(k, None)
    return env


def uncommitted_inputs(against="index", root=None):
    """Tracked files the manifest hashes whose bytes on disk are NOT what is
    being committed: against "index" (a commit in progress -- what the
    pre-commit hook asks) or "HEAD" (no commit in progress -- what the
    highway's rehash asks). None if git cannot answer.

    A255 (2026-10-04). The hook regenerated the manifest on any commit where no
    STAGED file also had unstaged changes, and called that never describing
    content the commit does not contain. A tracked file modified and not
    staged at all passed straight through: driven in a scratch worktree, a
    probe line in an unstaged covenant_model.py went into the manifest the
    commit carried (876e926b5d8c on disk, 94fa05d5f15f committed). The highway
    erred the other way: it refused over ANY dirty tracked file, including the
    outputs this manifest never hashes, so with the nightly models modified it
    could never run. Both now ask this one question."""
    import subprocess
    cmd = ["git", "diff", "--name-only", "-z"] + (["HEAD"] if against == "HEAD" else [])
    try:
        # In THIS folder the hook's GIT_INDEX_FILE is the index being committed, and
        # is exactly what to ask; another root must not inherit it.
        r = subprocess.run(cmd, cwd=root or HERE, capture_output=True, timeout=60,
                           env=repo_env() if root else None)
    except Exception:                                        # noqa: BLE001
        return None
    if r.returncode != 0:
        return None
    out = []
    for rel in r.stdout.decode("utf-8", "replace").split("\0"):
        parts = rel.split("/")
        if not rel or rel == "MANIFEST.sha256" or any(d in SKIP_DIR for d in parts[:-1]):
            continue
        if hashed_name(parts[-1]):
            out.append(rel)
    return sorted(out)


# Files whose bytes are the content, and must never be touched. Everything
# else in this repository is text that git stores with LF and checks out on
# Windows with CRLF.
BINARY_EXT = {".png", ".jpg", ".jpeg", ".gif", ".zip", ".msi", ".db", ".key",
              ".pyc", ".ico", ".pdf", ".exe", ".dll", ".woff", ".woff2"}


def sha(rel):
    """sha256 of a file's CONTENT, with line endings normalised for text.

    WHY, MEASURED 2026-09-04. A manifest written on this Windows machine could
    never verify on Linux, and CI had been reporting G1 BLOCKED for that reason
    alone: 70 of the 487 files listed -- every .bat, and much else -- differ
    between the working tree here and the bytes git stores, because git keeps
    LF and checks out CRLF. The hashes were describing a platform, not a
    delivery.

    The CI log states the principle in its own words while failing on it: "a
    Windows reader and a POSIX reader must not be told different things about
    the same repository." So text is hashed with CRLF folded to LF, which is
    what git stores and what every other machine will see, and binary files
    are still hashed byte for byte because for them the bytes ARE the content.

    This does not weaken the check. A changed character still changes the
    hash. What it stops detecting is the line ending a checkout happened to
    use, which was never a property of the delivery.
    """
    ext = os.path.splitext(rel)[1].lower()
    with open(os.path.join(HERE, rel), "rb") as fh:
        data = fh.read()
    if ext not in BINARY_EXT and b"\x00" not in data[:8192]:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def tracked():
    """What git ships. A manifest written from the raw disk listed untracked
    residue (.fuse_hidden*, *.PRE-LAUNCHBUNDLE, C2_RESULT.txt) and a clean
    checkout in CI reported every one of them MISSING (2026-09-02, run
    33697588403). None if git is unavailable -- then the walk is all there is."""
    import subprocess
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=HERE, capture_output=True,
                             timeout=30).stdout.decode("utf-8", "replace")
    except Exception:                                        # noqa: BLE001
        return None
    names = {n for n in out.split("\0") if n}
    return names or None


def main():
    # --write-if-clean[=HEAD]  write only if every hashed file on disk is what
    # the commit contains (index, for the pre-commit hook) or what HEAD holds
    # (=HEAD, for the highway). Exit 3 = left alone, and it says which files.
    # --dry with it reports the decision and writes nothing.
    clean_arg = next((a for a in sys.argv if a.startswith("--write-if-clean")), None)
    if clean_arg:
        against = "HEAD" if clean_arg.endswith("=HEAD") else "index"
        dirty = uncommitted_inputs(against)
        if dirty is None:
            print("left alone: git could not say what %s holds, so a manifest written now could "
                  "describe content no commit contains" % ("HEAD" if against == "HEAD" else "the commit"))
            return 3
        if dirty:
            print("left alone: %d hashed file(s) on disk differ from %s (%s) -- a manifest written now "
                  "would describe content no commit contains"
                  % (len(dirty), "HEAD" if against == "HEAD" else "what is being committed",
                     ", ".join(dirty[:6]) + (" ..." if len(dirty) > 6 else "")))
            return 3
        if "--dry" in sys.argv:
            print("would write: every hashed file on disk matches %s" % against)
            return 0
        sys.argv.append("--write")
    files = sorted(shipped())
    if "--write" in sys.argv:
        t = tracked()
        if t is not None:
            dropped = [f for f in files if f not in t]
            files = [f for f in files if f in t]
            print("--write: %d files git tracks; %d on disk but not shipped, skipped"
                  % (len(files), len(dropped)))
    if "--write" in sys.argv:
        with open(MAN, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("# covenant bundle manifest -- sha256 of every shipped file.\n")
            fh.write("# Keys, databases and logs are deliberately NOT in here.\n")
            for rel in files:
                fh.write("%s  %s\n" % (sha(rel), rel))
        print("wrote %s over %d files" % (MAN, len(files)))
        return 0
    if not os.path.exists(MAN):
        print("no MANIFEST.sha256 -- run with --write")
        return 2
    want = {}
    # A525 (2026-12-05). A path listed twice used to take the LATER hash without a word: a manifest with a wrong
    # pin and then a right one for the same file verified clean. And "x.py" and "./x.py" were two keys for one
    # file. A manifest is one pin per file, named the one way --write names it (relative, forward slashes, no
    # "." or ".." step, no doubled slash); anything else is refused, naming the row. Guard: test_vb3.
    row_of, repeated, odd = {}, [], []
    for n, line in enumerate(open(MAN, encoding="utf-8"), 1):
        line = line.rstrip("\n")
        if line and not line.startswith("#"):
            h, rel = line.split("  ", 1)
            if rel != posixpath.normpath(rel) or rel.startswith(("/", "../")) or "\\" in rel or rel in (".", ".."):   # ".." alone: Codex, second review 2026-12-05
                odd.append((rel, n))
                continue
            # Compared without regard to capitals (Codex, third review 2026-12-05): on Windows "a.txt" and "A.TXT"
            # are one file, so the two rows were two pins for it and both were accepted. No two tracked paths
            # here differ only by capitals (counted: 0), so no honest manifest is refused by this.
            key = rel.casefold()
            if key in row_of:
                repeated.append((rel, row_of[key], n))
            else:
                row_of[key] = n
            want[rel] = h
    if odd or repeated:
        for rel, n in odd:
            print("NOT A CANONICAL PATH  %s (row %d)" % (rel, n))
        for rel, first, again in repeated:
            print("LISTED TWICE  %s (rows %d and %d)" % (rel, first, again))
        print("%d manifest row(s) refused: one pin per file, named the way --write names it"
              % (len(odd) + len(repeated)))
        return 1
    # isfile, not exists (2026-12-05): a row naming a folder was opened as a file and crashed the check.
    bad = [r for r in want if not os.path.isfile(os.path.join(HERE, r))
           or sha(r) != want[r]]
    extra = [r for r in files if r not in want]
    for r in bad:
        print("CHANGED/MISSING  %s" % r)
    for r in extra:
        print("NOT IN MANIFEST  %s" % r)
    print("%d in manifest, %d changed or missing, %d untracked"
          % (len(want), len(bad), len(extra)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
