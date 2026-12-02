# Post-quantum and lattice-break plan: measured first, nothing wired (2026-12-01)

Written by Claude (an AI) in a side session, at the operator's word of 2026-12-01 ("So we should probably
protect against that as well"), after Anthropic's four lattice papers of 2026-11-30. **This is a plan and a
measurement. It changes no code.** Nothing here goes onto the live signing path without his word and a guard
driven both ways (CLAUDE.md rules 8 and 10). A prototype is listed in section 7 with its bars written before
any of its code exists; it starts only if he says go.

Line references are to `origin/main` at `65e20750`.

---

## 0. What this plan is a delta to (rule 10, looked back first)

- `tools/lookback_index.py find` for crypto / signature / quantum / lattice / Ed25519 / post-quantum: no header
  on quantum or lattice. Related records: A445 (nonce replay across restarts), A466 (`A466-VERIFIER-SALT`),
  A392 (grid verifier scope). None concerns algorithm choice.
- **Earlier post-quantum work exists outside `main`, and this plan does not replace it:**
  - a local, unpushed branch `claude/a507-multi-algo` (`covenant_multialgo.py`, an identity bound to RSA,
    Ed25519 and ML-DSA-65 / ML-KEM-768). Its A-number collides with `main`'s A507, which is about something else.
    Its own record retracts one of its claims. The retraction: **the RSA key cannot vouch for the key that is
    meant to outlive it**, and pinning whatever binding a verifier first sees lets anyone who can forge RSA
    mint a binding in the victim's name. Section 4.4 is built on that lesson.
  - a quorum plan of 2026-11-22 and a sealed-mail design, kept in an unpublished repository on another
    machine. This repository is public, so their contents are **not described here**. Before anything in
    section 4 is built, the two must be read side by side with this one. This plan's one new point (section 3)
    is to be checked against them, not assumed missing from them.
- The brief that started this plan said no repository under the home folder uses ML-KEM or ML-DSA. **That is
  not so:** `covenant_multialgo.py` on the branch above has 25 lines naming them. The brief also listed
  Ed25519 in `covenant_study.py`. **That file has no Ed25519 on `origin/main` or in the live tree** (0 hits,
  case-insensitive).

---

## 1. First pass: the census (rule 2: by discovery; rule 3: two routes; rule 4: units)

**Population.** Every git-tracked `*.py` file at `65e20750`: 724 files, 0 parse errors. 200 of them import a
crypto module (`cryptography`, `hashlib`, `hmac`, `secrets`, `ssl` and the other names in the script).

**Route 1 (text).** `git grep -l` over all tracked files. **Route 2 (AST).** Every import and every
attribute/name token in each parsed file. Script and raw output: kept in the session scratchpad, not
committed (`crypto_census.py`, `census.json`).

**Unit: FILES containing a primitive** (not calls, not call sites):

| primitive | files (AST) |
|---|---|
| SHA-256 | 162 |
| RSA (key type) | 40 |
| RSA-PSS | 24 |
| Ed25519 | 7 |
| AES-GCM | 4 |
| SHA3-256 | 3 |
| ECDSA (exchange APIs) | 2 |
| MD5 | 2 |
| RSA-OAEP | 2 |
| SHA-512 | 2 |
| scrypt | 1 |
| HKDF | 1 |

**The routes reconcile on RSA:** text finds 45 files, AST finds 40 `.py` files, and the 5 others are the
non-Python copies under `docs/variants/` (4) and `docs/PHONE_INSTALL_REVIEW.md`. **Unit: CALLS** for SHA-256:
267 `hashlib.sha256(...)` calls in 142 files. The brief's 293 is another population or unit (perhaps the
live tree, or counting `hashes.SHA256()` as well); it is not this one, and the two are not compared here.

**What the census cannot see.** Non-Python crypto (the openssl CLI, ssh, git, WireGuard); dynamic imports by
string (`importlib.import_module`); crypto inside third-party libraries (TLS in `requests`, exchange SDKs); a
helper that signs with a key handed to it by another module (covered below by reading the call sites, not by
the census).

### 1.1 Every use, by purpose (production code; tests and simulations exercise the same schemes)

| use | scheme | where (read) | ours to change? |
|---|---|---|---|
| ledger transaction signatures | RSA-2048-PSS-SHA256 over a domain-framed payload | `Transaction.sign` / `.verify`, `covenant_unified_v8.py:2214` / `:2222` | yes: consensus-critical |
| node / operator identity, privileged requests | RSA-2048-PSS, `X-Operator-*` headers | `sign_operator_request`, `covenant_unified_v8.py:2072`; verified at `:8956`, `covenant_mycelium.py:125`, `covenant_daily_plan.py:985`, `covenant_spore.py:425` | yes |
| stake, stake actions, succession heartbeat and confirm, code signatures, ledger events | RSA-2048-PSS | `covenant_unified_v8.py` (the `verify_*` functions listed by `grep -n "def "`) | yes |
| blocks | **not signed**: SHA-256 hash link plus proof-of-work | `Block.compute_hash`, `covenant_unified_v8.py:2331` | yes |
| head commitment (out-of-band publication of repo state) | RSA-PSS, hash-chained | `covenant_head_commit.py`, `verify_head_commitment.py` | yes: slow path |
| grid guard, grid ledger verifier | RSA-PSS | `covenant_grid_guard.py`, `verify_grid_ledger.py` | yes |
| spore road, actuator guide, consent release, trading-bridge verify | RSA-PSS | `covenant_spore.py`, `covenant_actuator_guide.py`, `covenant_consent_release.py`, `covenant_trading_bridge.py` | yes |
| chain anchoring (seal root, memory root written as a tx) | RSA via a tx | `covenant_anchor.py`, `witness_memory_root.py`, `covenant_client.py`, `covenant_app.py` | yes |
| onboarding roster | Ed25519 **or** RSA, chosen by the key's type; the roster's `alg` field is excluded from the signed bytes (`covenant_onboard.py:292`) | `covenant_onboard.py`, `tools/arm_onboard_golive.py` | yes |
| **sealed mail v1** (daily plan and decisions, via Google/Yahoo mail) and the spore road that rides it | RSA-OAEP-2048 wraps an AES-256-GCM content key; RSA-PSS sender signature (`covenant_sealed_mail.py:15`) | `covenant_sealed_mail.py` | yes: **exposed today** (section 2) |
| repository seal at rest | AES-256-GCM, key from scrypt (passphrase) or HKDF (keyfile) | `covenant_seal.py` | yes, symmetric |
| succession recovery material | HMAC-SHA256 and XOR shares along a guardian path | `covenant_path_pattern.py` | yes, symmetric |
| fingerprints, Merkle roots, manifest, PoW | SHA-256; the Golden Age hash is SHA3-256 | many | yes |
| MD5 | feature hashing into buckets (not security) | `covenant_octopus.py`, `covenant_tetsu_reflex.py` | n/a |
| exchange API auth | Ed25519 / ECDSA JWT (Coinbase CDP), HMAC-SHA512 (Kraken) | `venues.py`, `coinbase_balance.py`, `kraken_balance.py` | **no**: the exchange chooses |
| device tunnels | WireGuard (Curve25519) under headscale/Tailscale; node gossip has **no app-layer encryption** inside it | outside the code | no (configuration only) |
| mail and web TLS | the provider's TLS | `covenant_notify.py` (`ssl`) | no |

**Crypto agility today: half-built.** `SIG_ALGO_RSA = "rsa2048-pss-sha256"` exists (`covenant_unified_v8.py:1465`),
`sig_keygen` refuses an unknown algorithm (`:2047`), and the sender puts it in an `X-Operator-Algo` header
(`:2094`). **None of the four verifier sites listed above reads that header** (git grep at `65e20750`: one hit,
the sender). Transaction payloads carry no algorithm id; the verifier assumes RSA-PSS. Sealed mail carries a
signed version number `v`.

---

## 2. Exposure, by kind of use

| kind | what a quantum computer (CRQC) does to it | when it matters |
|---|---|---|
| signatures (all RSA/Ed25519 rows) | forges, **at the time it exists**. Every identity's RSA public key is on the chain, so after a CRQC anyone could spend from or speak as any identity | from the day a CRQC exists; history stays safe only if it is anchored by something a CRQC cannot forge (hashes, section 4.2) |
| sealed mail v1, spore road | recovers the AES key from the RSA-OAEP wrap and reads the plaintext | **today**: blocks already sent through Google/Yahoo can be stored now and read later (harvest now, decrypt later) |
| node gossip over WireGuard | recovers session keys from recorded handshakes | today, same reason, for traffic recorded off the wire |
| AES-256-GCM, HMAC-SHA256, scrypt/HKDF | Grover search: 256-bit keys keep ~128 bits | not a practical concern |
| SHA-256 / SHA3-256 links, Merkle roots, PoW | at most a square-root speed-up on preimages | not a practical concern for links; PoW difficulty is a separate, economic question |

---

## 3. The new point: why a classical + lattice hybrid does not hedge this paper

> **Qualified by the quorum, 2026-12-02 (section 9).** All five seats agree in direction. Two (ChatGPT, Grok) add
> that breaking RSA does not by itself give enough quantum power to defeat ML-DSA, and that the result is far from
> practical. So the hash and pre-shared legs are **diversification against correlated risk**, and ML-KEM/ML-DSA
> stay in the hybrid. The section below stands as written.

As confirmed by search on 2026-12-01 (secondary reports of the paper, not the 283-page paper itself): the
attack is **quantum** and quasi-polynomial, on module lattices of small rank over power-of-two cyclotomic
rings, including random search Module-LWE: the structure ML-KEM and ML-DSA use. A cited cryptographer calls
it impractical, with running time far worse than exponential in the module rank, and says it does not reach
unstructured lattices (FrodoKEM). It does not break ML-KEM or ML-DSA as specified.

| scenario | RSA / Ed25519 / X25519 | ML-KEM / ML-DSA | SLH-DSA (hash) | AES-256 / pre-shared secret |
|---|---|---|---|---|
| S1: a CRQC, lattices hold | broken | hold | hold | hold |
| S2: a classical lattice break, no CRQC | hold | broken | hold | hold |
| **S3: a CRQC that also runs an improved form of this attack** | broken | broken | hold | hold |

The hybrid "RSA and ML-DSA, both must verify" protects in S1 and S2. **This paper's attack is shaped like S3:
the threat to lattices arrives with the same machine that breaks RSA.** If it is ever improved to reach
ML-KEM/ML-DSA parameters, a classical + lattice hybrid falls all at once. So **a hedge against this paper needs
one leg that is neither classical nor lattice**:

- for **signatures**: hash-based, SLH-DSA (FIPS 205). It rests only on hash functions the chain already depends on;
- for **sealing**: a symmetric secret both ends already share (made in person, never sent), mixed into the
  content key. Optionally, later, a code-based KEM (HQC, selected by NIST as a non-lattice backup). It is not
  standardised as FIPS yet, and no install here has it (not measured).

---

## 4. Design: every gain with its cost

### 4.1 Hybrid, both must verify (fast path: transactions, operator requests)
- **Gain:** S1 and S2 each need to break both legs. ML-DSA-65 is cheap. Measured in the laptop `.venv`
  (cryptography 50.0.0): signature 3309 B, public key 1952 B, ~1.2 ms to sign, ~0.2 ms to verify.
- **Cost:** about 3.3 KB more per transaction and 2 KB more per identity. **Every node must run a library that
  has ML-DSA before any node may require it**; today the laptop's nodes do not (section 5). It does **not**
  cover S3 (section 3). Consensus-critical: a change to what every node accepts.

### 4.2 SLH-DSA beside RSA on the slow path (head commitments, retraction records, release and pin manifests)
- **Gain:** covers S1, S2 **and** S3. Head commitments already hash-chain the repository's state and are
  published out of band. If they are also SLH-DSA-signed, **history up to the last commitment stays provable
  after any of the three scenarios**, even if fast-path signatures can be forged from then on.
- **Cost (measured, openssl CLI 3.5.5 in WSL; times include starting the CLI):**

  | set | signature | public key (DER) | sign | verify |
  |---|---|---|---|---|
  | SLH-DSA-SHA2-128s | 7856 B | 50 B | ~420 ms | ~26 ms |
  | SLH-DSA-SHA2-128f | 17088 B | 50 B | ~36 ms | ~28 ms |
  | SLH-DSA-SHA2-192s | 16224 B | 66 B | ~725 ms | ~22 ms |
  | SLH-DSA-SHA2-256s | 29792 B | 82 B | ~899 ms | ~23 ms |

  Git-for-Windows' openssl 3.5.7 runs the same sets more slowly (128s: ~1353 ms sign; process start on
  Windows is heavier). **No Python install here exposes SLH-DSA** (cryptography 43, 46 and 50 were measured;
  none has the module). So signing would go through the openssl CLI, which is a subprocess and a new
  dependency on its version. Recommended set: **SLH-DSA-SHA2-128s**, the smallest signatures, for records made
  a few times a day.
- **Not chosen: stateful hash signatures (XMSS/LMS).** They are smaller, but reusing a state after a backup
  restore leaks the key. This record already has restore and rollback problems (A445), so that risk is not taken.

### 4.3 An algorithm id inside every signed payload
- **Gain:** a scheme can be added or retired without a fork. The verifier dispatches by **the id it reads from
  the signed bytes**, checked against a pinned allow-list, never by the key's type alone. An unknown id is
  refused, not skipped.
- **Cost:** a new domain-frame version for every signed kind (`COVENANT_TX_V2` and so on); both versions
  accepted during a transition window. That is consensus-critical for transactions.
- **Two places today where an id exists but is not bound:** the `X-Operator-Algo` header, which is sent and never
  read, and the onboarding roster's `alg`, which is excluded from the signed bytes. Neither is a hole as the code
  stands, because each verifier hard-codes or type-checks the scheme. **But either becomes a downgrade path the
  day a verifier starts trusting it.** The rule: an id is trusted only if it is signed.

### 4.4 Where a verifier learns a new key: in a record that already exists, while RSA still stands
- **Gain:** closes the first-contact hole that A507's retraction found. A companion key (ML-DSA, SLH-DSA) is
  written into a tamper-evident record **before** RSA can be forged: a chain transaction signed by the RSA key
  and the new key, or a head commitment. Every verifier then reads the same binding from the record, not from
  whoever speaks first. The minimum set of legs for that identity is in the same record, so dropping a leg is a
  refusal, not a downgrade.
- **Cost:** the window closes on the day RSA becomes forgeable. Identities not bound by then cannot be bound
  safely afterwards, except in person. **Timing is the whole cost:** binding early is cheap, binding late is
  impossible.

### 4.5 Sealed mail and the spore road (exposed today)
- **Gain:** a content key that mixes classical, ML-KEM **and** a pre-shared symmetric secret survives S1, S2
  and S3. The symmetric leg needs only HKDF and AES-GCM, **which the phone's cryptography 42.0.8 already has**.
  So the phone can carry the S3-proof leg today, without any post-quantum library.
- **Cost:** a meeting in person per device pair; a restored backup without the secret must refuse rather than
  fall back. Blocks already sent under v1 stay readable to anyone who stored them. Nothing fixes the past, so
  **the earliest switch protects the most**.
- **Reconcile first:** the earlier sealed-mail design held elsewhere (section 0) is the place this belongs, not
  a new module here.

### 4.6 What the phone build can carry
- Measured by reading `covenant-phone/app/requirements-android.txt`: `cryptography>=41.0,<43`, with 42.0.8
  given there as the newest Android wheel ("Chaquopy cannot compile Rust"). So: **no ML-KEM, ML-DSA or
  SLH-DSA on the phone through `cryptography`.**
- **What the phone build uses today** (covenant-phone `origin/main` at `3653f86`, read with `git grep`; first
  relayed by the session that started this one, then re-run here):
  - **no lattice or hash-based scheme at all**: 0 hits for mlkem / mldsa / slhdsa / ML-KEM / ML-DSA / SLH-DSA /
    Kyber / Dilithium / SPHINCS / bouncycastle. The same holds at the local checkout's branch head `b814509`,
    25 commits behind.
  - **Python (Chaquopy):** RSA with `padding.PSS` (16 occurrences in 4 files, one a test) and `OAEP` (2, in
    `app/src/main/python/entry.py`), plus AES-GCM. Files: `entry.py`, `cold_start_verifier.py`, `consent_sign.py`.
  - **Java:** `AES/GCM/NoPadding` (2, `KeyVault.java`, Android KeyStore) and a SHA-256 `MessageDigest` in 4
    files.
  - **Gradle:** no crypto library. The one `implementation` line is ML Kit text recognition.
  - The version actually installed on the device was **not measured**: `run-as` is refused on a release build.
- **Device, as relayed from adb on 12-01 (not read here):** S25+ (SM-S936U), Android 17, Snapdragon 8 Elite,
  8 cores, 11.4 GB RAM. Ample for verifying, but none of these routes has been timed on it.
- **Three routes for the phone, none measured:**
  - **(a) A pure-Python SLH-DSA verifier** on `hashlib`, which has SHA-256 and SHAKE. It needs only hashes and
    only verifies; its speed is unknown. Verifying is thousands of hash calls. Signing in pure Python would be
    far slower and is not proposed.
  - **(b) A Java library on the app side.** BouncyCastle provides ML-DSA and SLH-DSA, but it would be the build's
    first crypto dependency: a supply-chain cost and a larger APK. Whether Android 17's own platform crypto
    offers either scheme was not examined.
  - **(c) The phone stays classical**, and the plan says so in plain words. The phone then signs and verifies
    with RSA only, and anything it vouches for is S1-exposed. The shared-secret leg of 4.5 still works with
    no post-quantum library.
- The static-import trap applies: any new module must be imported lazily by name from anything in
  `run_node.py`'s closure. Otherwise it widens the phone's import closure (M5.2) and turns the APK build red.

### 4.7 Tunnels
WireGuard supports a pre-shared key mixed into every handshake, which protects recorded traffic against S1 and S3.
Whether headscale/Tailscale let us set one was not examined. App-layer sealing of gossip is the alternative,
and a larger change. Both are configuration or capability decisions, and both are his.

---

## 5. Libraries: what each install can run (measured by running keygen, sign/verify or encap/decap, and a tampered input that must be refused)

| install | Python | cryptography / OpenSSL | ML-DSA-65 | ML-KEM-768 | SLH-DSA |
|---|---|---|---|---|---|
| laptop, packaged system Python (**runs nodes A, B, C** and the commit hook) | 3.12.10 | 43.0.3 / OpenSSL 3.3.2 | no | no | no |
| laptop `.venv` | 3.12.10 | 50.0.0 / OpenSSL 4.0.1 | **yes** | **yes** | no (no module) |
| laptop WSL Ubuntu `python3` | 3.14.4 | 46.0.5 / OpenSSL 3.5.5 | no | no | no |
| laptop WSL `openssl` CLI | n/a | OpenSSL 3.5.5 | yes | yes (and X25519MLKEM768) | **yes, all 12 sets** |
| laptop Git-for-Windows `openssl` CLI | n/a | OpenSSL 3.5.7 | yes | (list not read) | **yes** (sets above run) |
| phone (Chaquopy), app code | by reading only | pinned `>=41.0,<43` (42.0.8 named as newest wheel); installed version not measured | no (0 hits in the app) | no | no |
| CI | by reading only | `requirements.txt`: `>=41.0,<51` | UNDETERMINED (depends on the wheel CI resolves) | UNDETERMINED | no |
| towers F, G, H; TETSU's PC | **UNDETERMINED** | no SSH server on any of them; `/health` reports no library versions | | | |

**A trap found while measuring:** the system Python's `cryptography` lives in the **user** site-packages. Under
`python -I` (isolated mode, used by the hands' runner per A467) that interpreter sees **no `cryptography` at
all**. Anything that verifies signatures under `-I` with that interpreter would fail closed. Whether any
production path does this was not checked.

The first `cryptography` release with `mldsa`/`mlkem` is somewhere between 46.0.5 (absent) and 50.0.0
(present); not narrowed further.

---

## 6. Order of work (each step his decision; none started)

> **Superseded by section 9's order (quorum Z6, 2026-12-02).** The list below is kept as first written.

1. **Sealed mail / spore road** (4.5): exposed today. Reconcile with the earlier design, then switch.
2. **Slow-path SLH-DSA** (4.2) beside RSA on head commitments and retraction records. It covers S3 and touches
   no consensus rule.
3. **Bind companion keys into the record while RSA stands** (4.4). Cheap now, impossible later.
4. **Algorithm id inside signed payloads** (4.3); the unread header and the unsigned `alg` fixed or removed.
5. **Upgrade the nodes' install** (section 5) on every node before any node requires ML-DSA.
6. **Fast-path hybrid** (4.1) last, with every node's agreement. Consensus-critical.
7. Tunnels (4.7) and HQC: watch, decide later.

---

## 7. Prototype, if he says go: bars written before any code

Nothing below exists. Each bar is fixed now, and none is to be moved to pass (rule 8). All of it is off the
live path: new files and tests only.

- **P1. A crypto census guard.** A test recomputes section 1's census and compares it with a pinned list (file →
  primitives). Bar: green on `main`; **red** when a probe file adding a new signing site (for example an
  Ed448 import) is present; green again when the probe is retired to `.trash/`. Driven both ways, as the R1
  tombstones are.
- **P2. SLH-DSA-SHA2-128s over a head commitment via the openssl CLI.** Bars: the signature is exactly 7856 B;
  3 of 3 tampered inputs are refused (one bit flipped in the payload, in the signature, in the public key);
  signing takes under 5 s on the laptop; an install without SLH-DSA reports UNDETERMINED, never a pass.
- **P3. Algorithm-id binding.** A signed record whose id is stripped, changed to a weaker one, or changed to an
  unknown one: 3 of 3 refused. An id outside the signed bytes is ignored, never trusted.
- **P4. A pure-Python SLH-DSA verifier for the phone.** Bar: it agrees with the openssl CLI on every shared
  vector, tampered ones included, with no disagreement allowed. Laptop time is reported. **Phone time stays
  UNDETERMINED until it runs on the phone.**

---

## 8. Measured, and not

**Measured here (2026-12-01):** the census (section 1, both routes, units stated); the X-Operator-Algo
consumers; the onboarding `alg` exclusion; blocks unsigned; the five laptop installs in section 5, by running
each scheme with a tamper check; SLH-DSA sizes and CLI timings.

**Read, not run:** the phone's pin and its app code at `3653f86` (section 4.6); CI's pin; the paper's claims (secondary reports, 2026-12-01).

**Not measured, UNDETERMINED:** towers F, G, H and TETSU's libraries; the phone's actual install and its
speed; whether any production path runs signature checks under `python -I`; whether headscale/Tailscale allow a
WireGuard pre-shared key; pure-Python SLH-DSA speed; the earlier plan and sealed-mail design, which were
**not read in this session**; CI's resolved `cryptography` version.

**Scope is not a measurement (rule 5):** which identities to bind first, and whether the fast path should ever
carry SLH-DSA, are his decisions, taken together with Tetsu's.

---

## 9. Quorum Z6 (2026-12-02): what the majority changed

His words: "run that plan by the quorum and go with consensus regarding 147".
- **The packet.** The plan's four decisions as questions, 2,360 characters, the same text for every seat
  (sha256 begins 52ca90d7c94e).
- **Seats.** ChatGPT, Gemini, DeepSeek, Mistral and Grok, through the operator's own browser.
- **Record.** The answers are kept verbatim in the private quorum record (Z6). The repository is public, so only the
  counts are here.

| question | result |
|---|---|
| Q1, adopt as the direction | **5 of 5 YES WITH CHANGES** |
| Q2, the key claim | 5 of 5 agree in direction; 2 qualify it (section 3's note) |
| Q3, the order | **3 of 5: algorithm id first.** 2 keep the order; 2 run steps 1 and 3 together |
| Q4, the phone | **3 of 5: (a)**, verify-only; 1 for (b); 1 for (c) |

**The order, as the majority changed it** (each step still his decision; none started):
1. **Algorithm id inside every signed payload** (was 4). Every later step makes mixed-era records, and without the id
   in the signed bytes none of them can be read unambiguously later. It is also the cheapest step.
2. **Sealed mail / spore road** (was 1). It is exposed today.
3. **Slow-path SLH-DSA** beside RSA (was 2).
4. **Bind companion keys into the record while RSA stands** (was 3). Two seats would run this alongside step 2; that
   is a minority view.
5. Upgrade every node's install (was 5).
6. Fast-path hybrid, ML-DSA kept (was 6).
7. Tunnels and code-based KEMs (was 7).

**The phone: route (a), a verify-only, pure-Python SLH-DSA verifier.**
- It must match NIST's known-answer vectors, tampered ones included, before it verifies anything. P4's bar in
  section 7 already requires agreement with the openssl CLI; the NIST vectors are added to it.
- Mistral's dissent is the reason the vectors are required: a hand-written verifier is the component that must not
  fail.
- Until it passes, the phone is classical-only, said plainly (route c).

**Single-seat points, carried into the build, not adopted by majority:**
- proof of possession, revocation and rotation for companion keys;
- history anchored independently of its own signatures;
- who holds the pre-shared secret, and how it is recovered when a machine dies (this must be answered before step 2
  ships);
- bind an SLH-DSA companion key in step 4, not only ML-DSA;
- HKDF with a per-message salt;
- a review date for step 7.

**Not a measurement (rule 5):** the quorum's majority is governance, not cryptographic validation (ChatGPT's own
words of caution). Every step still needs its own bars and his word.

