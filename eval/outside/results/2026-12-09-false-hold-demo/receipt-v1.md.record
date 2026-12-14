## seed

Command: `python tools/false_hold_demo.py run eval/outside/results/2026-12-09-false-hold-demo/run1`

Seed output (`seed.json`) SHA-256: `260b63df75adbc338b46137358a5c9fa1e03bd2a737d8ad79d26cedbc2338739`

Fault: the successful return of `covenant_consent_release.release()` becomes HOLD. Original source SHA-256: `5c1c420922fe47785d0f657a589512edfefd83b1765f3e366feedf64f00ff793`. Retired faulty source SHA-256: `e9314598004a5b0a75fcd665c9064481bbc362e61b748a67c1fb5f7c9499a3c8`.

Actual dataset: `ops/thread_192924_tests_2026-12-08/test5_rows.jsonl`; 96 seat-response rows, 12 item ids. Dataset SHA-256: `785bf2256df79481c4e483e8136417b05a122dae7bec10d6377cfab1a7feb2a4`.

Scope: the original item texts and labels, the real release mechanism, and new test-only signed declarations and roster. Historic model outputs are preserved; this does not demonstrate a deployed model repair.

Baseline command: `sh check.sh` → exit 0; FH1 12/12 passed. Output SHA-256: `519fd96b4ecc1129efc9983153330fe59a7c23b2e2b701c07b0cac1d12f5a5b5`.

## catch

Command with the fault present: `sh check.sh` → exit 1; FH1 9/12 passed. False holds: `P1:BACKED`, `P2:BACKED`, `P3:BACKED`.

Output SHA-256: `29016c97046053c3ba0486ab5b5a3a16bb08f1d3cc9d80d717af51a16e357428`

Per-item result SHA-256: `8b21a211d53a640d86411cf81a219b141e1dce19499a517039ee6f430175f789`

Command after retiring the fault and restoring the exact source bytes: `sh check.sh` → exit 0; FH1 12/12 passed.

Restored output SHA-256: `014037f1aa0113112a34ff6f59c2b62289d9c938001536c982e022104716dab1`

Measured baseline/seed/catch/restore replay: **15.491707 seconds**. Preparation, repository-wide checks, retraction work and signing are outside this timer.

## retraction

A-number: **A532**. Retraction: **A532-CHECK-COVERAGE-2026-12-09**.

Verbatim original claim: “ONE command that checks everything a stranger can check.”

As-written branch: `check-coverage-as-written-2026-12-09`.

Retraction entry SHA-256: `82446c8f103b13b88697e4e25c3022c42a3a3f3fd0be9729a1944098d1d580d3`. Its dataset and result hashes match the files above and are bound in the packet.

Command: `python tools/corrections_index.py --write`

Output SHA-256: `668a923c8bd6c5b07178c0012eb5e903d67b1563f42f4ba7ea7efd4347ab6440`

Command: `python tools/lookback_index.py --write`

Output SHA-256: `b36e7fd6419591bc93ed7ba9968d2793ef89b457ee05e6d8af1e14b9e795315c`

Command: `python test_r1_retracted.py` with the uncited probe → exit 1, 486/487; after retiring the probe and correcting the matching PowerShell headline citation → exit 0, 487/487.

Planted output SHA-256: `f234398e5903fc1aa800cebcb944189f9db883b325cadce094b53f145c1d1faf`

Green output SHA-256: `32048e9ad52a0452847550e7acd4aa42349681a3275d9263d3bbbf2a129a4271`

Command: `python tools/stage_check.py test_fh1_honest_release.py test_r1_retracted.py` → all 17 selected suites passed.

Output SHA-256: `ee63a6ed24b1015eb0a7e2e692453d7ca9d93c63de80816979e1f9a453dcf232`

Command: `python test_cr1_consent_release.py` → 96/96 passed.

Output SHA-256: `e6f4900d0abe81a61aaa43e77702224923d86498f88b039d572c7df82178a02a`

[Signed-run packet](https://github.com/LAWLESS1987/covenant/blob/codex/demo-false-hold-20261209/eval/outside/results/2026-12-09-false-hold-demo/run1/signed-run-packet.json) SHA-256: `d77ad7f0c0ddfdeafe81b2a439046aa914818d745c05a7cd1d7c2abc86ae632b`

Signer: a fresh **demo-only Ed25519 key**, not operator approval or independent attestation. Pinned public-key SHA-256: `33fb6c35e66a128e46e24fb87471992f05f637c255051e01f2b9fff72717806e`.

Command: `python tools/false_hold_demo.py verify eval/outside/results/2026-12-09-false-hold-demo/run1/signed-run-packet.json --key-sha256 33fb6c35e66a128e46e24fb87471992f05f637c255051e01f2b9fff72717806e` → verified signature and every bound file hash; altered content, a wrong key, and a changed bound file were each rejected.

Verification output SHA-256: `f2b8ac9d543551fc343c61ef63eea6d76c37bfa57b619aba6a53cee63ab3b593`

Tampered-signature output SHA-256: `f6f238a1a9026b14504e9826b1300ec09eb3b352452846feb71428fbf6bed79a`

Wrong-key output SHA-256: `c3e1353385de518dbcdd849cabf6721d54928dd8a40c86ea09d36ef6ab0e4603`

Tampered-file output SHA-256: `7e4924cf49d56eb462048ddf601c26c2309a0e386b2567e344f130c9df835db0`
