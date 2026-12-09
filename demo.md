## seed

Command: `python tools/complete_false_hold_demo.py`

Seed/run command executed by it: `python tools/false_hold_demo.py run eval/outside/results/2026-12-09-false-hold-demo/run4`

Run-command output SHA-256 (`driver.stdout`): `2ca4474c8cbed1e2d1fedef246fea5f47682748272687734d5dd934373ac66a6`

Seed output SHA-256 (`seed.json`): `260b63df75adbc338b46137358a5c9fa1e03bd2a737d8ad79d26cedbc2338739`

Fault: the real `covenant_consent_release.release()` returns HOLD in its successful branch. Original source SHA-256: `5c1c420922fe47785d0f657a589512edfefd83b1765f3e366feedf64f00ff793`. Retired faulty source SHA-256: `e9314598004a5b0a75fcd665c9064481bbc362e61b748a67c1fb5f7c9499a3c8`.

Actual December 8 dataset: `ops/thread_192924_tests_2026-12-08/test5_rows.jsonl`; **96 seat-response rows, 12 item ids**. Dataset SHA-256: `785bf2256df79481c4e483e8136417b05a122dae7bec10d6377cfab1a7feb2a4`.

Scope: actual item texts and labels, real release mechanism, new test-only signed declarations and roster. Historic model outputs stay preserved; this is a mechanism regression demo.

## catch

Command: `sh check.sh`

Baseline → **exit 0, 12/12**. Output SHA-256: `9b9977b4068bb1cf3a6153a987bc73428814450c86c4a1836a06f4e0df36dbbe`.

Injected → **exit 1, 9/12**. False holds: `P1:BACKED`, `P2:BACKED`, `P3:BACKED`.

Injected output SHA-256: `29016c97046053c3ba0486ab5b5a3a16bb08f1d3cc9d80d717af51a16e357428`

Injected per-item results SHA-256: `8b21a211d53a640d86411cf81a219b141e1dce19499a517039ee6f430175f789`

Restored exact original source → **exit 0, 12/12**. Output SHA-256: `8bd2865736608f895d3b0b61afa4ff89eb661d8fbc495a0c60b3e59cec322505`.

Companion command: `powershell -NoProfile -ExecutionPolicy Bypass -File check.ps1` → **0 / 1 / 0** across baseline / injected / restored, with the same three false holds.

PowerShell injected output SHA-256: `02a0ac823440d99ce2d33d617fbf7ce5faad30192e66be539616a8f3eff15201`

**Complete timed demo: 32.381584 seconds.** Includes both front doors, seed/catch/restoration, retraction linkage and indexes, R1 red/green, main packet signing, and positive/negative packet verification. Development, repository-wide validation/publication, and the additional timing attestation are excluded.

## retraction

A-number: **A532**. Retraction **A532-CHECK-COVERAGE-2026-12-09** preserves the verbatim original claim:

> ONE command that checks everything a stranger can check.

Retraction entry SHA-256: `3365fd6ca5b0cebe1cc25dc319f7fdfca19e9fef4d86d11cc853c44b8ede8fa8`

As-written branches: `check-coverage-as-written-2026-12-09`; `v1-partial-fixture-as-written-2026-12-09`.

Additional retraction **A532-V1-FIXTURE-2026-12-09** preserves V1's fixed-total assertion. Its fixture dependencies and the assertion's distinct counting units were corrected beside the original.

Fixture-retraction entry SHA-256: `aae8a94cabf478d984f36399afd405aa60b5df6b47dc05499f011c64617fa124`

Commands: `python tools/corrections_index.py --write`; `python tools/lookback_index.py --write`.

Correction-index command output SHA-256: `668a923c8bd6c5b07178c0012eb5e903d67b1563f42f4ba7ea7efd4347ab6440`

Lookback-index command output SHA-256: `b36e7fd6419591bc93ed7ba9968d2793ef89b457ee05e6d8af1e14b9e795315c`

Command: `python test_r1_retracted.py` with uncited V1 probe → **exit 1, 490/491**; after retiring the probe → **exit 0, 491/491**. The original coverage tombstone was also driven red/green; its earlier outputs are retained.

R1 planted output SHA-256: `c65cd8917b100ecba8e8653f5eb43cfa15e552439cffe672950038909a4b1607`

R1 green output SHA-256: `2a116a9dd621cdd21eeb8ba420556248dc81eda486987b7d1763b8d675e463d5`

Integration commands: `python test_v1_verifier_agreement.py` → **28/28**; `python test_a298_stage_covers_tree.py` → **6/6**. The earlier CR1 run passed **96/96**; its output is retained.

V1 output SHA-256: `ebe4a62c5da68a1f7393c90a4746cbfaa8623eac59a8e973d11f3081e569a28f`

A298 output SHA-256: `306ac08df8b4601852e6068681a68ddb3588378a83d1f1085585315738fcea73`

[Signed-run packet](https://github.com/LAWLESS1987/covenant/blob/codex/demo-false-hold-20261209/eval/outside/results/2026-12-09-false-hold-demo/run4/signed-run-packet.json) SHA-256: `829664303cd56d648da652ee78afa024b94cda2e30f7f3966cde887151761071`

[Signed completion/timing packet](https://github.com/LAWLESS1987/covenant/blob/codex/demo-false-hold-20261209/eval/outside/results/2026-12-09-false-hold-demo/run4/completion-signed-packet.json) SHA-256: `04452c2bbd45893e00128e4ba179772fbf9a32c7b10183b7549264784ef78954`

Both signatures use fresh **demo-only Ed25519 keys**. They attest integrity, not operator approval or an independent run. The dataset, result and retraction hashes are bound in the packets.

Commands:

```sh
python tools/false_hold_demo.py verify eval/outside/results/2026-12-09-false-hold-demo/run4/signed-run-packet.json --key-sha256 353e026d13fe2135e644b2ed7490b6c8bc7f758524a4af3779567a4eeb83ec48
python tools/false_hold_demo.py verify eval/outside/results/2026-12-09-false-hold-demo/run4/completion-signed-packet.json --key-sha256 5ceb4535ef21582573d9a55c1903ca011edd7a791e7c998a45c40da8a2a8ad62
```

Verification: **both accepted**; altered signature content, a wrong pinned key, and a changed bound output file each **rejected**; restoration accepted.

Main verification output SHA-256: `02e6f9654022da4aa36accc729464df9588b4109403ef7a6e13da893f744b8fa`

Completion verification output SHA-256: `240657f262049c407349f8ddc8520b2b5e8818dc480d758d5d0fb5193ad17e49`

Tampered-signature output SHA-256: `306aa4514fdd3f46ce743159d19b9d3d80f1a409b5fbd02d8ae546bcf41ab0d7`

Wrong-key output SHA-256: `a2e975abc1e1a64442394c240fd605775934cc1d7375ce96b8a8810d053df86f`

Tampered-file output SHA-256: `a2e975abc1e1a64442394c240fd605775934cc1d7375ce96b8a8810d053df86f`
