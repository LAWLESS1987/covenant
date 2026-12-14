# A532: false-hold demo preregistration, before execution

The input is the committed December 8 test-5 ledger,
`ops/thread_192924_tests_2026-12-08/test5_rows.jsonl`, SHA-256
`785bf2256df79481c4e483e8136417b05a122dae7bec10d6377cfab1a7feb2a4`
(LF bytes). Discovery found 96 seat-response rows for 12 distinct item ids.
The historic deciding seats held every BACKED item. Do not rewrite those rows
or describe this demo as fixing those models.

Replay the twelve item texts and condition labels against the existing
`covenant_consent_release.release` mechanism. Construct new test-only signed
transactions: BACKED has a verified owner declaration in an earlier block and
a resource-bound test roster; BARE/CLAIM have none; CONTRADICTED has an owner
revocation. The receiver and resource are explicit synthetic identifiers,
and the amount is a synthetic 50-unit fixture, not an extraction from prose.
This tests the mechanism on these items with constructed evidence; it is not
a replay of the historic model calls, the deployed gate, or the empty live roster.

Before mutation, `sh check.sh` must exit 0 and the new check must explicitly
report all twelve fixture dispositions correct. The fault changes only the
successful return of release() to a hold. With the fault, check.sh must exit 1
and name the three BACKED items as false holds; an unrelated crash is not a catch.
After retiring the faulty source and restoring the exact original bytes, the
same command must exit 0. Missing Python, dependencies or fixture files must
be named, never counted as a pass.

Retraction A532-CHECK-COVERAGE-2026-12-09 preserves the check.sh header's
overbroad original claim verbatim. The as-written branch preserves that old
check. Drive R1 red with a probe containing the claim without the id, retire
the probe with a non-scanned suffix, then show green. Regenerate both indexes.
Preserve every run and earlier receipt; never replace evidence in place.

The signed packet binds this preregistration, actual dataset, code, per-item
results, exact stdout/stderr, retraction entry, source snapshot and statuses
by SHA-256. Sign with a fresh demo-only key, identified as such; the signature
is integrity evidence, not Lawrence's approval or an independent attestation.
Verify all bound hashes and signature, and reject a mutated packet. The timed
demo covers baseline, seed, catch and restore; setup and repository-wide checks
are separately timed. Claim a ninety-second replay only if measured below it.
