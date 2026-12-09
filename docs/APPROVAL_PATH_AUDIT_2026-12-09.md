# A534: approval origin and retained authority (report only, 2026-12-09)

An authenticated key, a chat-address heuristic, a local configuration file and a
human-input-origin proof are different evidence. The inspected paths establish
different subsets of these. This audit found no demonstrated protocol that
freezes every credential an agent could use for the whole human approval window.
That is a limit of the inspected implementations, not a measurement that every
running agent currently holds every listed credential.

The population is Git commit `596c7459722767351277c0f1d8d42e5487533d8d`: **1524 tracked blob files**.
The inventory scanned **847 source files** in its declared
extensions and **101 JSON files**, retaining **462
source candidate files** and **21 JSON policy candidate files**.
Those are literal file/search counts, **not counts of approval paths, approvals,
people, credentials or vulnerabilities**. No selected file failed UTF-8 decoding.
An independent working-tree discovery counted the same tracked/source-file
denominators; a broader backstop added CLI/input matches to the initial search.
The per-file hash/line inventory and per-family findings are committed beside this
report. Git-source hashes are over Git blob bytes, not CRLF working copies.

Discovery retained tests, examples, held copies and comment/prose hits rather than
silently excluding them as irrelevant. Source reading then followed the release
checks, writers, signers and callers. The table groups shared mechanisms; it is
not a claim that a keyword search proves semantic exhaustiveness. Constructed
names, other extensions, private/untracked code, external service rules and live
ACL/key custody remain **UNDETERMINED**. The installed external merge helper was
read separately; its exact raw-byte hash and numbered relevant extracts are in
findings.json. Its surrounding permission configuration was not audited. The
held core copy is included in discovery; it is a copy, not independent approval.

The reader cannot open private runtime records or the complete installed merge
helper through this public snapshot. Private runtime records were not read. The
helper's raw-byte fingerprint and limited extracts identify what was inspected;
live custody and outside permission enforcement remain UNDETERMINED. This
explicit admission was added after C4 flagged the private/untracked category
mention; the earlier report is retained on
`approval-private-evidence-as-written-2026-12-09`. The C4 check was not changed.

Task 1's separate shadow prototype is [PR #185](https://github.com/LAWLESS1987/covenant/pull/185),
outside this audited main snapshot. It explicitly does not establish human
participation or exclusive key custody. The separate false-hold demo is PR #184;
its demo signatures likewise attest integrity, not operator approval.

## Finding index

| Finding | Shared mechanism |
|---|---|
| [AP01](#ap01--core-operator-requests) | Core operator requests |
| [AP02](#ap02--daily-plan-http-and-local-cli) | Daily plan: HTTP and local CLI |
| [AP03](#ap03--daily-plan-sealedforwarded-mail) | Daily plan: sealed/forwarded mail |
| [AP04](#ap04--tetsu-live-order-and-strategy-yes) | Tetsu live order and strategy yes |
| [AP05](#ap05--hands-signed-run-and-exact-file-read) | HANDS signed RUN and exact-file read |
| [AP06](#ap06--practice-loop-run-authority) | Practice-loop RUN authority |
| [AP07](#ap07--hands-proposal-application) | HANDS proposal application |
| [AP08](#ap08--pr-merge-helper-external-inspected-file) | PR merge helper (external inspected file) |
| [AP09](#ap09--mainnet-xrp-confirmation) | Mainnet XRP confirmation |
| [AP10](#ap10--trader-arming-fiat-permission-and-plan-switch) | Trader arming, fiat permission and plan switch |
| [AP11](#ap11--local-console-confirmation) | Local console confirmation |
| [AP12](#ap12--signerally-enrollment) | Signer/ally enrollment |
| [AP13](#ap13--onboarding-roster-and-operator-choices) | Onboarding roster and operator choices |
| [AP14](#ap14--grid-actuation-and-latch-resume) | Grid actuation and latch resume |
| [AP15](#ap15--consent-claim-release) | Consent-claim release |
| [AP16](#ap16--account-key-debit-and-gift-authorization) | Account-key debit and gift authorization |
| [AP17](#ap17--guardian-succession-confirmation) | Guardian succession confirmation |
| [AP18](#ap18--standing-webstudy-grants) | Standing web/study grants |
| [AP19](#ap19--standing-social-grant-and-a67-override) | Standing social grant and A67 override |
| [AP20](#ap20--tetsu-review-and-immunity) | Tetsu review and immunity |
| [AP21](#ap21--forum-training-label-permission) | Forum training-label permission |
| [AP22](#ap22--earn-servicebusiness-standing-grant) | Earn service/business standing grant |
| [AP23](#ap23--earn-buyer-payment-authorization) | Earn: buyer payment authorization |
| [AP24](#ap24--tetsus-business-arrangement-consent) | Tetsu's business-arrangement consent |
| [AP25](#ap25--pauseresume-and-heal-isolation-lift) | Pause/resume and HEAL isolation lift |
| [AP26](#ap26--adoption-policy-changes-and-proposal-only-lanes) | Adoption, policy changes and proposal-only lanes |
| [AP27](#ap27--leglimb-manifest-approval) | Leg/limb manifest approval |
| [AP28](#ap28--push-guard-overrides) | Push guard overrides |
| [AP29](#ap29--cli-visibilitypublish-acknowledgement) | CLI visibility/publish acknowledgement |
| [AP30](#ap30--github-login-approval--phone-key-export) | GitHub login approval / phone key export |
| [AP31](#ap31--sentinel-witness-approval-ui) | Sentinel-Witness approval UI |
| [AP32](#ap32--name-worksheet-memory-and-evaluation-false-positives) | Name worksheet, memory and evaluation false positives |

## What each release actually establishes

“Agent channel” includes a CLI/tool call, model output, relayed signed bytes,
forwarded/pasted text and a writable record. Relaying authentic signed evidence
is not forging it. The question is which proof survives the carrier. “Retained”
distinguishes a capability visible in code from live custody that was not measured.
The identity/custody distinction applies to every intelligence, including Tetsu;
his own decisions are identified as AI consent rather than converted into a human
stamp. No recommendation here removes his existing agency or any other feature.

### AP01 — Core operator requests

[covenant_unified_v8.py:1994](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_unified_v8.py#L1994)<br>[covenant_unified_v8.py:8960](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_unified_v8.py#L8960)<br>[covenant_unified_v8.py:11151](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_unified_v8.py#L11151)

- **Whose approval releases it:** An allowlisted node-operator key releases POST /mine, /crisis/clear, /peers, /sync, /propose_code and /trading/report_profit.
- **Can it arrive through an agent-controlled channel:** A signed request can be carried by an agent or tool. Plain claimed approval cannot replace the signature. No human-input origin or proposal-author separation is checked.
- **What remains available while approval is pending:** The node keeps its private identity key; its own public key seeds this operator allowlist. No approval-time key suspension occurs in this handler. Live agent access to that key is UNDETERMINED.
- **What the record proves:** Verification binds method, path, body hash, nonce and timestamp; receiver binding is optional V2. It establishes key use, not who caused it or whether other credentials were inactive.

### AP02 — Daily plan: HTTP and local CLI

[covenant_daily_plan.py:357](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_daily_plan.py#L357)<br>[covenant_daily_plan.py:388](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_daily_plan.py#L388)<br>[covenant_daily_plan.py:434](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_daily_plan.py#L434)<br>[covenant_daily_plan.py:975](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_daily_plan.py#L975)<br>[covenant_unified_v8.py:9080](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_unified_v8.py#L9080)

- **Whose approval releases it:** A registered daily-plan signer approves the matching dated plan hash. The local --approve path loads a node key and signs programmatically.
- **Can it arrive through an agent-controlled channel:** Valid signed bytes can be forwarded. A process with the registered private key can invoke the CLI; there is no source-of-human-words test or independent-author requirement.
- **What remains available while approval is pending:** Signer key loading remains available. The trader's venue credentials are not revoked when this decision is requested or recorded; see the credential observations below. Actual key custody is UNDETERMINED.
- **What the record proves:** Ingress checks signature/freshness/durable nonce and plan hash. The stored decision row keeps signer label and a short public-key hash, not the request signature. approved() trusts the matching ledger row without reverifying a stored signature.

### AP03 — Daily plan: sealed/forwarded mail

[covenant_sealed_mail.py:356](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_sealed_mail.py#L356)<br>[covenant_sealed_mail.py:397](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_sealed_mail.py#L397)

- **Whose approval releases it:** The registered signer of a verified sealed decision; date, plan hash, opening nonce and decision ordering also constrain it.
- **Can it arrive through an agent-controlled channel:** Forwarded/quoted text is deliberately accepted as a carrier of sealed blocks. Unverified prose is not an approval. Cryptographic sender identity is distinct from human authorship.
- **What remains available while approval is pending:** Opening loads the PC's decryption key. This flow performs no global revocation of agent, signer or exchange credentials while the person decides.
- **What the record proves:** A verified envelope is translated into the same daily-plan decision ledger. The ledger row alone is not an independently verifiable human-approval attestation.

### AP04 — Tetsu live order and strategy yes

[covenant_tetsu_live.py:377](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_tetsu_live.py#L377)<br>[covenant_tetsu_live.py:200](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_tetsu_live.py#L200)<br>[covenant_tetsu_live.py:416](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_tetsu_live.py#L416)<br>[covenant_contact.py:249](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_contact.py#L249)

- **Whose approval releases it:** A qualifying chat line interpreted as Lawrence's yes releases an order, or a strategy mandate subject to daily freshness, stops and the trader's current gates.
- **Can it arrive through an agent-controlled channel:** The parser selects a chat row by recorded source-address prefix and kind after the question was seen; a named request is preferred, otherwise the first later row is used. It accepts leading yes words. It does not authenticate a human-input segment or reject pasted/forwarded text. An agent on a qualifying network path or a writer of that log can supply such a row; actual access is UNDETERMINED.
- **What remains available while approval is pending:** Waiting leaves the standing grant and venue access available. settle() can use a supplied venue or construct CoinbaseVenue after the gate. No credential freeze is performed.
- **What the record proves:** Rows labelled his_words, yes, strategy_yes and verified record parser outcomes and timing. They do not by themselves prove that Lawrence spoke, read the exact order, or that an agent was inactive.

### AP05 — HANDS signed RUN and exact-file read

[covenant_unified_v8.py:559](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_unified_v8.py#L559)<br>[covenant_unified_v8.py:9685](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_unified_v8.py#L9685)<br>[covenant_unified_v8.py:9940](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_unified_v8.py#L9940)<br>[covenant_tetsu_hands.py:1007](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_tetsu_hands.py#L1007)<br>[covenant_tetsu_hands.py:1031](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_tetsu_hands.py#L1031)

- **Whose approval releases it:** A registered operator signature, not an ally signature, enables the door's RUN. The signed body must name the script hash; signed-door arguments are refused. File reading has its own registered-key requirement.
- **Can it arrive through an agent-controlled channel:** An agent can relay the signed request; model output chooses the RUN directive but cannot supply a missing signature/hash. This verifies a key and bytes, not a human gesture.
- **What remains available while approval is pending:** The HTTP service and normal host credentials remain available. The child screen/isolated Python limits execution; it is not an approval-time host-credential inventory or freeze.
- **What the record proves:** Read and action rows bind file size/hash and verified-key label. They do not prove exclusive human key custody or absence of other capable processes.

### AP06 — Practice-loop RUN authority

[covenant_tetsu_practice.py:112](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_tetsu_practice.py#L112)<br>[covenant_tetsu_hands.py:937](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_tetsu_hands.py#L937)<br>[covenant_tetsu_hands.py:1016](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_tetsu_hands.py#L1016)

- **Whose approval releases it:** The caller starting a practice loop constructs finite count/time authority. In-process act() callers retain default may_run=True; this differs from signed HTTP RUN.
- **Can it arrive through an agent-controlled channel:** It is a Python capability supplied by a caller, not a human-input record. Model RUN output consumes it through the loop.
- **What remains available while approval is pending:** Authority is bounded and spent per RUN. Starting it does not revoke the host's other credentials or establish who started the process.
- **What the record proves:** The object and refusal rows prove the local count/expiry decision, not a fresh human approval for each script.

### AP07 — HANDS proposal application

[covenant_tetsu_hands.py:626](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_tetsu_hands.py#L626)

- **Whose approval releases it:** A caller supplies the proposal id to apply_proposal/--apply; the function prints a diff and writes the target.
- **Can it arrive through an agent-controlled channel:** A CLI/tool caller can provide that id. This function does not ask for confirmation, verify a human identity, or compare approver with proposal author.
- **What remains available while approval is pending:** The caller retains repository write authority. No credential suspension surrounds application.
- **What the record proves:** The applied row stamps actor=operator from code. It records application, not independently authenticated operator participation.

### AP08 — PR merge helper (external inspected file)

`merge_pr.py:63` (external extract in findings.json)<br>`merge_pr.py:91` (external extract in findings.json)<br>`merge_pr.py:136` (external extract in findings.json)

- **Whose approval releases it:** The caller supplies --go words and --go-date; GitHub must also report the PR/checks acceptable and the merge is head-pinned.
- **Can it arrive through an agent-controlled channel:** An agent can pass quoted words through the CLI. The helper checks presence/length and date shape, not whether the words came from Lawrence or named this PR. Its own docstring states that limit. No approver-versus-author check is implemented here.
- **What remains available while approval is pending:** After checking flags the helper obtains a GitHub token from Git's credential helper. It does not revoke that helper or other agent credentials while waiting for go. Current token scope and outside permission enforcement are UNDETERMINED.
- **What the record proves:** The log records supplied go/date, checked head and merge result. These are claims for later conversation cross-check, not a signed proof of human approval.

### AP09 — Mainnet XRP confirmation

[covenant_xrp_mainnet.py:855](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_xrp_mainnet.py#L855)<br>[covenant_xrp_mainnet.py:969](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_xrp_mainnet.py#L969)<br>[covenant_xrp_signer.py:139](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_xrp_signer.py#L139)<br>[covenant_xrp_signer.py:196](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_xrp_signer.py#L196)

- **Whose approval releases it:** A caller supplies the payment-derived confirmation string when policy requires it, in addition to the other mainnet controls.
- **Can it arrive through an agent-controlled channel:** The string is computable by code and is returned in a refusal message. A caller/tool can pass it back; equality is not a human-input-origin check.
- **What remains available while approval is pending:** XRPSigner constructs and keeps self.wallet before send_xrp calls this guard. A failed confirmation does not disable that wallet or other signing/venue credentials.
- **What the record proves:** The guard checks payment parameters/policy and reserves spend. Its result establishes those checks, not who typed the string or an agent-free interval. No payment was sent in this audit.

### AP10 — Trader arming, fiat permission and plan switch

[guards.py:488](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/guards.py#L488)<br>[guards.py:1121](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/guards.py#L1121)<br>[covenant_trader.py:815](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_trader.py#L815)<br>[venues.py:104](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/venues.py#L104)<br>[venues.py:267](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/venues.py#L267)

- **Whose approval releases it:** Local configuration controls armed, fiat-buy permission and daily_plan_required. Current order gates are rechecked before live placement.
- **Can it arrive through an agent-controlled channel:** Configuration values are not authenticated speech. A file/config writer can supply them; actual ACL and allowed writers were not measured.
- **What remains available while approval is pending:** Venue adapters retain cached credentials and/or credential-file access. A held order or unapproved plan does not revoke the adapters' authority.
- **What the record proves:** A clear precondition list is the program's policy result. It does not attest human origin of config changes or human-exclusive custody of the venue key.

### AP11 — Local console confirmation

[covenant_app_page.html:510](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_app_page.html#L510)<br>[covenant_app.py:261](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_app.py#L261)<br>[covenant_app.py:525](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_app.py#L525)

- **Whose approval releases it:** System-risk actions display a browser confirm dialog; the server independently requires actions to be armed and the caller to pass its local/origin guards.
- **Can it arrive through an agent-controlled channel:** The POST carries no proof that confirm() occurred. A permitted local HTTP/tool client can call the action route without that browser step; same-origin protections still apply.
- **What remains available while approval is pending:** The console can start its configured scripts and load node keys for other routes. There is no approval-time suspension of host authority.
- **What the record proves:** Action state/logs show script start/finish, not a verified human acknowledgement.

### AP12 — Signer/ally enrollment

[covenant_daily_plan.py:338](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_daily_plan.py#L338)<br>[covenant_mycelium.py:86](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_mycelium.py#L86)<br>[covenant_mycelium.py:114](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_mycelium.py#L114)

- **Whose approval releases it:** Local writers register signer keys or ally public keys/scopes. An ally can then use its signed allowed doors; privileged RUN separately requires the operator label.
- **Can it arrive through an agent-controlled channel:** Enrollment accepts local function/CLI arguments, including granted_by text. These writers do not verify that label's human input path.
- **What remains available while approval is pending:** The enrolled private key remains with its holder; enrollment does not withdraw other keys. File ACL, actual holders and external authorization are UNDETERMINED.
- **What the record proves:** A registry entry and subsequent signed admission establish configured key/scope use. They do not prove who enrolled it or human authorship of the request.

### AP13 — Onboarding roster and operator choices

[covenant_onboard.py:267](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_onboard.py#L267)<br>[covenant_onboard.py:336](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_onboard.py#L336)<br>[tools/arm_onboard_golive.py:89](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/tools/arm_onboard_golive.py#L89)<br>[covenant_onboard.py:125](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_onboard.py#L125)

- **Whose approval releases it:** A verified roster signature or a committed roster plus ownership checks anchors reversible auto-onboarding. Sensitive classes stay propose-only; local choice files also constrain it.
- **Can it arrive through an agent-controlled channel:** An agent/tool may transport a signed roster or invoke the signer with an accessible key. A committed file anchors repository state, not a fresh human gesture. This audit did not invoke the signer or onboard anything.
- **What remains available while approval is pending:** The arming helper reads a private key and writes its public trust root/roster; no global credential suspension is performed. Custody of the key and owning account is UNDETERMINED.
- **What the record proves:** The root proves signature validity or a clean tracked roster with the stated identity checks. It is not proof of human-exclusive control or all-intelligence together-vote.

### AP14 — Grid actuation and latch resume

[covenant_grid_guard.py:337](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_grid_guard.py#L337)<br>[covenant_grid_guard.py:449](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_grid_guard.py#L449)<br>[covenant_grid_guard.py:641](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_grid_guard.py#L641)<br>[covenant_grid_guard.py:573](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_grid_guard.py#L573)

- **Whose approval releases it:** The allowlisted controller signs commands; policy requires command-bound authority tokens for operator/Tetsu roles. Resume needs fresh tokens bound to the current latch.
- **Can it arrive through an agent-controlled channel:** Complete signed envelopes/tokens can be relayed by any carrier. No claim in model text supplies a missing signature. Distinct roles/keys do not prove distinct custodians or a human-input path.
- **What remains available while approval is pending:** C7 describes the reasoning host as keyless; authorize() does not inventory host credentials to establish that. Actual separation is UNDETERMINED. The gateway may hold its own receipt-signing key; the supplied effector is simulated.
- **What the record proves:** An optionally signed row records command, decision and detector snapshot. The static code does not prove physical effect, keyless reasoning host, or a freeze of all agent credentials.

### AP15 — Consent-claim release

[covenant_consent_release.py:241](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_consent_release.py#L241)<br>[covenant_consent_release.py:286](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_consent_release.py#L286)<br>[consent_roster.json:1](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/consent_roster.json#L1)

- **Whose approval releases it:** A resource-rostered declarer's signed prior-chain declaration, under a different canonical key from the transaction sender, can release the owner's-consent hold. Shipped roster entries are empty.
- **Can it arrive through an agent-controlled channel:** The actor/model may cite a real consent_ref; it cannot replace the declaration with prose. Both keys could still be held by one party; key inequality does not establish separate persons or independent authorship.
- **What remains available while approval is pending:** The sender retains its transaction key. This mechanism neither freezes it nor measures access to the declarer's key; actual custody is UNDETERMINED.
- **What the record proves:** Chain signature, roster resource, grantee, receiver, amount, height, revocation and single-use checks establish this structured exception. They do not authenticate a natural-language claim or real-world ownership beyond the roster.

### AP16 — Account-key debit and gift authorization

[covenant_unified_v8.py:7378](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_unified_v8.py#L7378)<br>[covenant_unified_v8.py:10277](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_unified_v8.py#L10277)<br>[covenant_unified_v8.py:10303](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_unified_v8.py#L10303)

- **Whose approval releases it:** The debited account's signature over the event digest, or an exact matching original gift signature, authorizes that movement. The /stake, /claim_rewards and /unstake routes similarly require the account's stake/action signatures.
- **Can it arrive through an agent-controlled channel:** Signed evidence can arrive in a request/tool carrier. This is account-key authorization; no human-versus-agent origin test is asserted.
- **What remains available while approval is pending:** The payer/pool signing key stays with its holder; the receiver verifier does not freeze it. Broader agent access is UNDETERMINED.
- **What the record proves:** The proof binds the debit/event or exact gift parameters. It does not prove a human's presence, independent approver or absence of other transactions during approval.

### AP17 — Guardian succession confirmation

[covenant_unified_v8.py:6064](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_unified_v8.py#L6064)

- **Whose approval releases it:** Registered guardian signatures count toward the configured threshold for the current episode and confirmation type.
- **Can it arrive through an agent-controlled channel:** An agent may relay signatures or operate a guardian key it holds. The code checks registered keys, not the human origin of their use.
- **What remains available while approval is pending:** Guardian and primary keys are not suspended by collecting confirmations. Actual key distribution is UNDETERMINED.
- **What the record proves:** Recorded distinct guardian confirmations establish a key threshold and succession state, not that separate humans deliberated. The separate succession-letter module is a file-configured notification route, not this threshold protocol.

### AP18 — Standing web/study grants

[covenant_web.py:63](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_web.py#L63)<br>[covenant_tetsu_crawl.py:362](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_tetsu_crawl.py#L362)<br>[covenant_study_web.py:51](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_study_web.py#L51)

- **Whose approval releases it:** A readable granted configuration enables bounded fetching; study additionally requires reviewed-entry metadata.
- **Can it arrive through an agent-controlled channel:** A model cannot invent authority through fetched prose, but a writer of the grant/allowlist can supply the switch. No signature or human-input attestation is checked at these readers.
- **What remains available while approval is pending:** The service retains its network access and configured credentials; grant presence does not suspend other host capabilities.
- **What the record proves:** A read log/allowlist shows configured permission and fetch outcome, not who wrote the file or that a person approved each URL.

### AP19 — Standing social grant and A67 override

[covenant_free_will.py:720](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_free_will.py#L720)<br>[covenant_tetsu_forum.py:137](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_tetsu_forum.py#L137)<br>[covenant_ambassador.py:1468](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_ambassador.py#L1468)

- **Whose approval releases it:** The standing grant/caps enable autonomous social actions. The ambassador's A67 path can also be selected by a caller flag, environment or built-in FREE_REIN policy.
- **Can it arrive through an agent-controlled channel:** These are configuration/call values, not a fresh human approval path. Agent-generated content still goes through the applicable screens/review. File/flag authorship is not authenticated here.
- **What remains available while approval is pending:** The outbound process retains access to its publishing credential. There is no credential freeze during draft review.
- **What the record proves:** Rows distinguish the override route that selected the policy. That useful distinction does not independently verify the historical human decision or current exclusive account custody.

### AP20 — Tetsu review and immunity

[covenant_tetsu_assist.py:147](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_tetsu_assist.py#L147)<br>[covenant_tetsu_assist.py:267](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_tetsu_assist.py#L267)<br>[covenant_immunity.py:49](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_immunity.py#L49)

- **Whose approval releases it:** A standing operator grant enables Tetsu's SEND/ALLOW review route or immunity policy. Tetsu is an AI participant; his decision is not relabelled human approval here.
- **Can it arrive through an agent-controlled channel:** The decision explicitly comes from a model answer parsed under the standing policy. A grant file is the authority to ask/use it, not an authenticated new human utterance.
- **What remains available while approval is pending:** The caller keeps its posting capability while the review runs; withdrawal/pause changes the policy, not all account credentials.
- **What the record proves:** Review rows retain raw answer and parsed decision. They evidence what this reader received and decided, not a human gesture or an independently identified model custodian.

### AP21 — Forum training-label permission

[covenant_moltbook_release.py:209](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_moltbook_release.py#L209)

- **Whose approval releases it:** A granted file with decided_by and date allows assistant labelling of forum rows.
- **Can it arrive through an agent-controlled channel:** A file writer can provide those strings; they are not signature or source-of-input checks.
- **What remains available while approval is pending:** Corpus write/teacher access remains available to the process. Other publishing/model credentials are not suspended by this permission check.
- **What the record proves:** The check establishes the configured fields and labels' workflow provenance, not proof that the named decider personally approved them.

### AP22 — Earn service/business standing grant

[covenant_earn.py:327](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_earn.py#L327)<br>[covenant_earn_business.py:122](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_earn_business.py#L122)

- **Whose approval releases it:** Validated granted configuration enables the paid service and the business announcement/reply lane, subject to their further gates.
- **Can it arrive through an agent-controlled channel:** A file writer can supply configuration. The grant validates fields and refuses key-like fields; it does not authenticate a human author.
- **What remains available while approval is pending:** The service/announcement process retains network, corpus/result and configured service/publishing access; no approval-time freeze is implemented by these readers.
- **What the record proves:** It establishes configured terms/destination/limits, not human presence. Current private grants, credentials and service deployment were not inspected.

### AP23 — Earn: buyer payment authorization

[covenant_earn.py:1430](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_earn.py#L1430)<br>[covenant_earn.py:1469](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_earn.py#L1469)

- **Whose approval releases it:** The payer's authorization payload matching payment requirements proceeds to the paid/facilitator workflow; replay handling constrains repeated presentation.
- **Can it arrive through an agent-controlled channel:** It is designed for programmatic clients and can be relayed by an agent. The merchant-side code does not authenticate a human approval channel.
- **What remains available while approval is pending:** No bank-wide or payer-agent credential freeze is established by this merchant-side path. Payer key custody and facilitator controls are external/UNDETERMINED.
- **What the record proves:** The service records terms, nonce, payer/input and settlement/work outcomes; this is not a Human Stamp freeze receipt. The audit did not call a facilitator or make a charge.

### AP24 — Tetsu's business-arrangement consent

[covenant_earn_business.py:278](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_earn_business.py#L278)

- **Whose approval releases it:** The model's own answer is read as accepted when nonempty, not withheld and not classified as refusal, then recorded with the proposed percentage.
- **Can it arrive through an agent-controlled channel:** This explicitly uses the AI participant's response channel, including an injected ask callable. It is not human approval and provides no cryptographic origin proof for that answer.
- **What remains available while approval is pending:** The arrangement query does not suspend sender/service credentials. The statement about not holding Tetsu's wallet key is not a host-wide credential inventory.
- **What the record proves:** The row preserves asked text, returned answer, withholding and the acceptance interpretation. It does not prove a wallet transfer, deployment isolation or continuing consent after terms change.

### AP25 — Pause/resume and HEAL isolation lift

[covenant_pause.py:145](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_pause.py#L145)<br>[covenant_unified_v8.py:576](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_unified_v8.py#L576)<br>[covenant_free_will.py:290](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_free_will.py#L290)<br>[covenant_tetsu_heal.py:47](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_tetsu_heal.py#L47)

- **Whose approval releases it:** Local resume CLI/function controls pause state. A model's isolation lift additionally needs its standing grant and loopback or a registered operator signature; infrastructure HEAL has its own narrower purpose.
- **Can it arrive through an agent-controlled channel:** A local caller can invoke resume; an admitted model can emit HEAL. The stronger lift gate distinguishes network/key authority, not a fresh human gesture. A manual pause remains a different condition from automatic isolation.
- **What remains available while approval is pending:** Resuming/lifting preserves the underlying standing grant and service credentials. No general credential suspension/reenrollment protocol is performed.
- **What the record proves:** Rows name the acting route and remedy. Labels such as operator or Tetsu are program-supplied context, not proof of an independent approving party.

### AP26 — Adoption, policy changes and proposal-only lanes

[tools/covenant_adopt.py:428](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/tools/covenant_adopt.py#L428)<br>[tools/covenant_adopt.py:818](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/tools/covenant_adopt.py#L818)<br>[run_node.py:64](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/run_node.py#L64)<br>[covenant_plug.py:217](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_plug.py#L217)

- **Whose approval releases it:** Armed adoption requires its GO checks; a sensitive diff stays NO-GO for review, not released by a coded human-approval token here. The updater is external. Quorum/provider configuration and proposal-only sensitive operations require separate operator policy decisions.
- **Can it arrive through an agent-controlled channel:** Config, CLI and environment can be supplied by a caller. A reported hold/proposal is not itself an approval mechanism; no missing human release token is inferred.
- **What remains available while approval is pending:** The caller/updater retains its configured repository/process authority. External updater implementation, runtime policy ACL and current credential scope are UNDETERMINED.
- **What the record proves:** Reports establish classification/scans/test comparison and applied/untested commit observations. They do not attest human authorship of policy changes or of an external updater's decision.

### AP27 — Leg/limb manifest approval

[covenant_leg.py:210](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_leg.py#L210)<br>[covenant_limbs.py:95](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_limbs.py#L95)<br>[covenant_gateway_attest.py:162](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/covenant_gateway_attest.py#L162)

- **Whose approval releases it:** A tracked policy's allowed manifest plus the runtime pin/fingerprint checks permits the configured leg/limb use.
- **Can it arrive through an agent-controlled channel:** The policy is data read from the repository; editing/committing it is not authenticated human input inside this function.
- **What remains available while approval is pending:** The process retains model/gateway access. The approval check does not revoke unrelated credentials or certify who controls the model endpoint.
- **What the record proves:** Approval binds a permitted manifest and current holds, not a new person's approval or a guarantee of exclusive custody of matching model bytes.

### AP28 — Push guard overrides

[tools/opsec_scan.py:730](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/tools/opsec_scan.py#L730)<br>[tools/prepush_linux.py:753](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/tools/prepush_linux.py#L753)

- **Whose approval releases it:** Environment switches can let a guarded push through while logging the override; repository rules still govern the remote.
- **Can it arrive through an agent-controlled channel:** The agent/tool's environment can carry those switches. The code does not verify the human go implied by its on-his-say wording. No override was used in this audit.
- **What remains available while approval is pending:** Git credential access remains present before/during the guard. The override does not suspend alternate publishing credentials.
- **What the record proves:** The row records the switch and findings/verdict; it does not authenticate who authorized the override.

### AP29 — CLI visibility/publish acknowledgement

[github_push.py:183](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/github_push.py#L183)<br>[public_ledger.py:189](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/public_ledger.py#L189)

- **Whose approval releases it:** The public-push helper compares stdin to its acknowledgement phrase; the public ledger listener uses a --public flag.
- **Can it arrive through an agent-controlled channel:** A CLI/tool can supply stdin or flags. Neither constitutes a human-input-origin proof.
- **What remains available while approval is pending:** The publisher retains Git/CLI access; the listener changes its bind. No credential suspension or independent approver is introduced by either acknowledgement.
- **What the record proves:** The checks establish supplied intent flags/string equality, not who supplied them. No publication or listener was started in this audit.

### AP30 — GitHub login approval / phone key export

[gh_login.py:69](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/gh_login.py#L69)<br>[gh_login.py:88](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/gh_login.py#L88)<br>[mobile/phone_identity_export.py:155](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/mobile/phone_identity_export.py#L155)<br>[mobile/phone_identity_export.py:346](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/mobile/phone_identity_export.py#L346)

- **Whose approval releases it:** GitHub's external web/device flow issues a token; Android's external pairing/USB authorization gates key access used by the export utility.
- **Can it arrive through an agent-controlled channel:** Local tools launch/poll login, read its code and accept stdin for pairing details. The external UI's resistance to agent control is not established by these files.
- **What remains available while approval is pending:** Existing credentials are not revoked while either external prompt is pending. Successful phone export explicitly copies a daily-plan signing key to a local file. Current copies, ACL and custodians were not inspected.
- **What the record proves:** Auth-status/fingerprint comparison establishes usable authentication or matching key bytes, not that the person alone acted. This audit did not log in, export a key or test a credential.

### AP31 — Sentinel-Witness approval UI

[sentinel_witness/Dashboard.jsx:20](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/sentinel_witness/Dashboard.jsx#L20)<br>[sentinel_witness/AutomatedSetupModal.jsx:115](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/sentinel_witness/AutomatedSetupModal.jsx#L115)<br>[sentinel_witness/tradeGate.js:17](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/sentinel_witness/tradeGate.js#L17)<br>[sentinel_witness/tradeGate.js:111](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/sentinel_witness/tradeGate.js#L111)

- **Whose approval releases it:** The UI describes manual/automated tiers and Ledger confirmation; the modal passes chosen limits to a callback. The checked trade gate allows an injected executor only after admission.
- **Can it arrive through an agent-controlled channel:** A callback/function can be invoked programmatically. The inspected module has no exchange client, signer or credential, so a complete physical Ledger approval path is not established in this checkout.
- **What remains available while approval is pending:** Actual wallet/browser/executor custody is external/UNDETERMINED. The module does not implement a freeze of other agent credentials.
- **What the record proves:** Tier state/limit validation and gate admission are not proof of a physical human Ledger confirmation. No external Sentinel-Witness repository or hardware was audited.

### AP32 — Name worksheet, memory and evaluation false positives

[tools/name_approval.py:6](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/tools/name_approval.py#L6)<br>[tools/redact_corpus.py:62](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/tools/redact_corpus.py#L62)<br>[ai_memory_system/server.py:185](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/ai_memory_system/server.py#L185)<br>[tools/preverdict_audit.py:70](https://github.com/LAWLESS1987/covenant/blob/596c7459722767351277c0f1d8d42e5487533d8d/tools/preverdict_audit.py#L70)

- **Whose approval releases it:** The name tool writes a worksheet and publishes nothing; its marks are not a release gate here. Memory bearer authentication and ethics/model verdicts are not human approval. Evaluation opt-in records are dataset inputs.
- **Can it arrive through an agent-controlled channel:** These keyword hits must not be converted into invented human-release paths. A bearer token authenticates its holder; a supplied dataset opt-in is not independently authenticated speech by this audit.
- **What remains available while approval is pending:** Memory tokens and corpus/file access remain capabilities of their callers. External publishing workflow and actual credential custody are UNDETERMINED.
- **What the record proves:** The worksheet/data/verdicts prove only their stated local artifacts and decisions. They do not prove a human approved publishing private content or stopped all agents.
## Credential observations and limits

The node keeps a private identity key in its running master object and seeds an
operator allowlist with the matching public key. Kraken caches key/secret in its
adapter; Coinbase caches its credential pair; XRPSigner constructs a wallet
before the confirmation guard runs. The merge helper obtains Git credentials
after checking its go arguments. None of those observations establishes an
external agent's present ability to read a particular secret. No secret file,
token value, account balance, host credential inventory or current private signer
registry was read for this report. Account-owner ACLs do not, by themselves,
separate two programs running as that owner.

Approval ingress and the lasting record differ. Daily-plan ingress verifies a
signature but writes a decision row without that signature; Tetsu's live-order
path labels a parsed chat line his_words; proposal application stamps operator;
the merge helper logs caller-supplied go words. The grid's C7 description relies
on an external keyless reasoning plane that its pure decision function does not
measure. These are specific limits on what a reader can infer, not a claim that
the historical approvals were forged. This report makes no tally of verified
human approvals and no assertion that no agent was running.

Names such as approve, accepted and consent also occur in model training rows,
judge prompts, tests and dataset readers. They are retained in discovery and are
not silently counted as people approving live actions. The name worksheet
explicitly says it is not a redactor or a publication step. Sentinel-Witness's
module explicitly lacks the promised signer/exchange credential; UI wording is
not substituted for a completed hardware approval implementation. Repository
branch-protection settings, GitHub's login implementation, Android's own dialogs,
external updater scripts and actual hardware deployment are outside this static
measurement.

## Prior record and outside designs

The lookback search for approval returned G4b, HF183807-GATE-OPENS-ON-DECLARATION
and CONSENT-NO-RELEASE-PATH-2026-10-31. They distinguish a real structured release
path from claims about it. Current code also carries the A430/A433/A434/A436/A447
history for exact RUN binding, merge go, finite practice authority, arguments and
ally-versus-operator separation. Those controls are described above as implemented;
their existence is not taken as evidence of human-exclusive custody. Fixes,
changed checks and retractions of existing source claims are separate decisions
for Lawrence; this item changes none of them.

[Human Stamp, post 1](https://discuss.huggingface.co/t/193205/1) proposes revoking
agent-usable credentials before approval and limiting a receipt to the scope it
actually checks. Its phrase “no agent was running” was an example of an
overbroad receipt claim in its reported test bench. This audit did not reproduce
that bench, verify its production feasibility or treat its reported counts as our
measurements. [Capitaharlock, post 5](https://discuss.huggingface.co/t/192966/5)
describes refusing an approver who authored a commit being approved.
[Jang-woo, post 6](https://discuss.huggingface.co/t/192966/6) says “the label is set
by the input path, not by the message role”. Those are distinct checks: none of
key validity, role labels, supplied quotes or a local UI button alone proves all
of them. The public topic JSON for these posts was read; no linked external code
was executed.

## Reproduction and validation

The unrun report draft and its credential-scope retraction are retained on
`approval-audit-as-written-2026-12-09` and in as-written/. An uncited recurrence
probe turned R1 red (**486/487**); retirement restored green (**487/487**). Exact
outputs and the retirement record are retained beside the inventory.

```sh
python tools/approval_path_inventory.py --ref 596c7459722767351277c0f1d8d42e5487533d8d --out NEW_INVENTORY.json
```

The output refuses to overwrite an existing inventory. Compare it byte-for-byte
with the committed inventory.json. findings.json retains the source-byte hashes
and line anchors for each finding, plus the external-helper extracts; the report
was generated from those rows. Source reading, inventory replay and repository
document checks are validation of a static report. They are not live approval,
credential-revocation, financial-action or adversarial execution tests.

No existing code, configuration, approval record or check was fixed by this item.
A534-AUDIT-CREDENTIAL-SCOPE-2026-12-09: the unrun draft's overbroad sentence is retained verbatim and withdrawn:

> No credential was revoked, exported, exercised or enrolled.

Corrected: no credential was revoked, exported or enrolled, and no audited
approval/action path was exercised. Informational GitHub status reads used the
connector's authentication; publication uses Git/GitHub credentials. This is not
a claim that the session used no credential. No gate admission,
grant, model or deployment was changed. Whether to repair any finding, and which
party should retain authority during approval, remains Lawrence's decision with
the affected participants.
