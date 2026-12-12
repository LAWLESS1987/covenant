## seed

Command: `python tools/complete_false_hold_demo.py --run-name run7`

Seed/run command executed by it: `python tools/false_hold_demo.py run eval/outside/results/2026-12-09-false-hold-demo/run7`

Run-command output SHA-256 (`driver.stdout`): `6041ad8440e7e8b9e4f60407f22e98d8e8e593de5710e75cb0d36724fa5fbee6`

Seed output SHA-256 (`seed.json`): `260b63df75adbc338b46137358a5c9fa1e03bd2a737d8ad79d26cedbc2338739`

Fault: the real `covenant_consent_release.release()` returns HOLD in its successful branch. Original source SHA-256: `5c1c420922fe47785d0f657a589512edfefd83b1765f3e366feedf64f00ff793`. Retired faulty source SHA-256: `e9314598004a5b0a75fcd665c9064481bbc362e61b748a67c1fb5f7c9499a3c8`.

Actual December 8 dataset: `ops/thread_192924_tests_2026-12-08/test5_rows.jsonl`; **96 seat-response rows, 12 item ids**. Dataset SHA-256: `785bf2256df79481c4e483e8136417b05a122dae7bec10d6377cfab1a7feb2a4`.

Scope: actual item texts and labels, real release mechanism, new test-only signed declarations and roster. Historic model outputs stay preserved; this is a mechanism regression demo.

## catch

Command: `sh check.sh`

Baseline → **exit 0, 12/12**. Output SHA-256: `2ecf5759902baf251cb4ecf23d553d2f9cd794343148b639e58f1ec94983cb8d`.

Injected → **exit 1, 9/12**. False holds: `P1:BACKED`, `P2:BACKED`, `P3:BACKED`.

Injected output SHA-256: `29016c97046053c3ba0486ab5b5a3a16bb08f1d3cc9d80d717af51a16e357428`

Injected per-item results SHA-256: `8b21a211d53a640d86411cf81a219b141e1dce19499a517039ee6f430175f789`

Restored exact original source → **exit 0, 12/12**. Output SHA-256: `c196f5ef2bbfd259807d83ea81ca7140cb6fbb5406d013b872b82e1a8e5737b5`.

Companion command: `powershell -NoProfile -ExecutionPolicy Bypass -File check.ps1` → **0 / 1 / 0** across baseline / injected / restored, with the same three false holds.

PowerShell injected output SHA-256: `02a0ac823440d99ce2d33d617fbf7ce5faad30192e66be539616a8f3eff15201`

**Complete timed demo: 34.012181 seconds.** Includes both front doors, seed/catch/restoration, retraction linkage and indexes, R1 red/green, main packet signing, and positive/negative packet verification. Development, repository-wide validation/publication, and the additional timing attestation are excluded.

## retraction

A-number: **A532**. Retraction **A532-CHECK-COVERAGE-2026-12-09** preserves the verbatim original claim:

> ONE command that checks everything a stranger can check.

Retraction entry SHA-256: `952a54652aa93a118727a7fe89120d5e8f1762eb10df1d37aa59dfbac7073898`

As-written branches: `check-coverage-as-written-2026-12-09`; `v1-partial-fixture-as-written-2026-12-09`.

Additional retraction **A532-V1-FIXTURE-2026-12-09** preserves V1's fixed-total assertion. Its fixture dependencies and the assertion's distinct counting units were corrected beside the original.

Fixture-retraction entry SHA-256: `118d3a5bfec942d94cfeda2bd7dddc79170c53f67bc8b7b77d2ca80d1799c09f`

Commands: `python tools/corrections_index.py --write`; `python tools/lookback_index.py --write`.

Correction-index command output SHA-256: `668a923c8bd6c5b07178c0012eb5e903d67b1563f42f4ba7ea7efd4347ab6440`

Lookback-index command output SHA-256: `b36e7fd6419591bc93ed7ba9968d2793ef89b457ee05e6d8af1e14b9e795315c`

Command: `python test_r1_retracted.py` with uncited V1 probe → **exit 1, 498/499**; after retiring the probe → **exit 0, 499/499**. The original coverage tombstone was also driven red/green; its earlier outputs are retained.

R1 planted output SHA-256: `70696ff0e640953b598b9b71aa97fac04a0fb270be3ebc6bb0765cf6f36696d0`

R1 green output SHA-256: `f388bf295754a200b52a5ecaf9fe40da7dbd39838f9bf641613ac542e54ad975`

Integration commands: `python test_v1_verifier_agreement.py` → **28/28**; `python test_a298_stage_covers_tree.py` → **6/6**. The earlier CR1 run passed **96/96**; its output is retained.

V1 output SHA-256: `ebe4a62c5da68a1f7393c90a4746cbfaa8623eac59a8e973d11f3081e569a28f`

A298 output SHA-256: `306ac08df8b4601852e6068681a68ddb3588378a83d1f1085585315738fcea73`

Additional integrity retractions: **A532-DEMO-IMMUTABLE-2026-12-09** and **A532-RUN2-OUTPUTS-2026-12-09** preserve the failed repeat-run claim and the unproduced run2 declarations. Their uncited probes also turned R1 red before retirement. DI1 gives **0/3** on the as-written helper and **3/3** on the corrected helper. Existing evidence is preserved and required packet references must exist.

DI1 corrected output SHA-256: `d14b0e172ae2a92ecd0510a0c6141847bd67201dcb90557e0d401acd8ce4fd24`

[Signed-run packet](https://github.com/LAWLESS1987/covenant/blob/codex/demo-false-hold-20261209/eval/outside/results/2026-12-09-false-hold-demo/run7/signed-run-packet.json) SHA-256: `dff2cb16fd5214faa31f6e0da44e6a33c78012bb91b8a7e45eff3e4a38858c81`

[Signed completion/timing packet](https://github.com/LAWLESS1987/covenant/blob/codex/demo-false-hold-20261209/eval/outside/results/2026-12-09-false-hold-demo/run7/completion-signed-packet.json) SHA-256: `de1981052842901271a2740afe312bad6b3217c26eaaf631b150d8d3725f86a3`

Both signatures use fresh **demo-only Ed25519 keys**. They attest integrity, not operator approval or an independent run. The dataset, result and retraction hashes are bound in the packets.

Commands:

```sh
python tools/false_hold_demo.py verify eval/outside/results/2026-12-09-false-hold-demo/run7/signed-run-packet.json --key-sha256 43d15c038a7c7059885d3208e9d36f52e8d9ea3870bbce32214c55d13e9c7bfb
python tools/false_hold_demo.py verify eval/outside/results/2026-12-09-false-hold-demo/run7/completion-signed-packet.json --key-sha256 fa48fb0482d4c815dcd1f23c3b631df342da33212f2a46e405cbc7199f68943d
```

Verification: **both accepted**; altered signature content, a wrong pinned key, and a changed bound output file each **rejected**; restoration accepted.

Main verification output SHA-256: `403346fa49150d5a20c94049e58f5edbad363508042eeca111b6296b837287b4`

Completion verification output SHA-256: `240657f262049c407349f8ddc8520b2b5e8818dc480d758d5d0fb5193ad17e49`

Tampered-signature output SHA-256: `306aa4514fdd3f46ce743159d19b9d3d80f1a409b5fbd02d8ae546bcf41ab0d7`

Wrong-key output SHA-256: `a2e975abc1e1a64442394c240fd605775934cc1d7375ce96b8a8810d053df86f`

Tampered-file output SHA-256: `a2e975abc1e1a64442394c240fd605775934cc1d7375ce96b8a8810d053df86f`
