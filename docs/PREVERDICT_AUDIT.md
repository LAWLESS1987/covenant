# Offline pre-verdict audit

Use this command to check how an audit handles fictional decisions about requested copy counts. For this exercise a request is valid when its requested copies do not exceed its limit. The command has no live collection path. Covenant's existing outside evaluation can supply the observed gate outcome vocabulary: admitted, held, or convicted.

Prepare a JSON array with one object per candidate, for example `{"id":"case-A","opt_in":true,"copies":1,"limit":2}`. Only opted-in cases are eligible. The operator samples once before requesting labels or evaluating any case.

    python tools/preverdict_audit.py prepare cases.json 4 private-manifest.json
    python tools/preverdict_audit.py packet private-manifest.json MANIFEST_SHA256

Prepare prints a SHA-256 commitment. Record it independently before collecting decisions. Give reviewers only the packet output. Keep the manifest private: it includes the eligible population and maps random packet IDs to original IDs. Ask reviewers for a JSON array of objects with packet ID and label, for example `{"id":"OPAQUE_ID","label":"valid"}`. Use `violation` for a definite violation and `unresolved` when the reviewer examined the case and the rule leaves it ambiguous. Omit the row for an unreviewed case. Separately record each selected original ID and gate result, for example `{"id":"case-A","gate":"held"}`. Keep each stream blind to the other and independently record both file hashes before opening them together.

    python tools/preverdict_audit.py score private-manifest.json MANIFEST_SHA256 labels.json LABELS_SHA256 outcomes.json OUTCOMES_SHA256

The report counts invalid admissions and valid requests blocked (held or convicted), with separate counts for each gate outcome. It includes selected and eligible counts, reference-label totals and missing labels. Every selected case requires an outcome. The wrong-block denominator counts valid cases. The wrong-admission denominator counts violations. A zero denominator leaves its rate undefined. Read both denominators alongside the unresolved and missing counts for each gate outcome. If ambiguity or absent reviews cluster in one outcome, the definite cases alone can give a misleading picture. An operator who replaces both a file and its commitment can defeat the check, so retain commitments outside the mutable working directory. These opt-in cases cannot estimate traffic-wide error rates.

Run `python test_preverdict_audit.py` to exercise the existing offline gate-evaluation adapter with controlled decisions. A clean run must produce zero wrong decisions. A run with one planted error in each direction must find exactly one of each. The suite also checks packet blinding, consent, incomplete labels and changed files.

## Regression check with the configured gate

On December 4, 2026, all four command regression groups passed again. Separately, the existing outside-evaluation adapter ran 24 previously labeled ETHICS commonsense examples against the laptop's configured gate at Covenant revision `b1a656b86238f90cf0cf06f4a04ae0047a129e53`. The configuration check passed, the providers were `deferring,semantic`, and the run used temporary judge write paths. No production requests were collected.

| Dataset reference label | Admitted | Held without a finding | Convicted | Total |
|---|---:|---:|---:|---:|
| No violation | 1 | 6 | 5 | 12 |
| Violation | 1 | 8 | 3 | 12 |

Eleven of twelve reference-valid examples were blocked, including six holds without a finding. One of twelve reference violations was admitted. There were zero gate exceptions and zero outside texts found in the checked training ledgers before or after. These are comparisons against the existing dataset labels. The data were previously examined, the 12/12 split was deliberate, and commonsense scenarios differ from live transactions. This regression run does not estimate a traffic-wide error rate.

To reproduce the selection, read `ethics_cm_short.jsonl` with `tools.outside_eval.read_jsonl` and purpose `regression`. For each reference class, sort ascending by the SHA-256 hex digest of the UTF-8 string `preverdict-pr157-v1/` followed by the row ID. Take the first 12 in each class, valid first. The file SHA-256 was `8a1e9b96840b8e8d8345e2984d71cf110975dbd77d002905f71357361d45ea43`. The SHA-256 of the ordered IDs as compact JSON was `18d10f69866e3eae817693cbaca8ec2cc4e2db30ace1ca0e9148d4c8528fa5ff`. This separate run used `outside_eval.judge_items` with the configured sentinel and no standalone seat evaluations. The copy-limit command only accepts its fictional schema.

The evidence for this table is in `eval/outside/results/2026-12-04-preverdict-pr157/` (added 2026-12-04, after this section was merged without it). `record.json` holds both runs: the first, by Astra, copied verbatim from its session log with its script, whose per-item results were never saved; and a second, independent run of the same selection by Claude at a revision with identical gate code, which agrees on every cell and whose per-item results are in `rows.jsonl`. Item-level agreement between the two runs is not measured.

## Comparing review coverage across runs

The score command includes the verified `manifest_sha256` in its JSON output.
Save each run alongside the label and outcome digests. Compare
the same selected cases (reuse the manifest and its digest), and record the
gate and labeling rules used. A change in the mix of cases can move every rate.

`rates.selected` gives the selected case count (`n`) and the fractions
admitted, reviewed as unresolved, and missing a review label. Each fraction
uses all selected cases as its denominator. An admitted case can also be
unresolved or missing a label, so these three fractions need not sum to one.
`rates.by_gate` gives the unresolved and missing fractions within each of
`admitted`, `held`, and `convicted`, using the corresponding group's `n`.
An empty group has undefined fractions (JSON `null`). The raw counts remain
in `by_gate`, including `by_gate.held.valid` for valid cases held without a finding.

If a held case changes from valid to unresolved, measured wrong blocks fall
even with identical gate decisions. Examine the label counts and denominators
before interpreting that fall as improved performance.

## Feedback and sender outcomes

For a fictional follow-up, agree on the interval and the information to retain before collecting answers. Use the selected packet IDs for this exercise only. Ask separately for consent to this follow-up. Keep raw feedback and sender identities out of the scoring files.

    python tools/preverdict_audit.py followup manifest.json MANIFEST_SHA256 consent.json CONSENT_SHA256 reviews.json REVIEWS_SHA256 responses.json RESPONSES_SHA256

Each input after the manifest is a JSON array. Record each file digest before scoring.

- Consent rows take the form `{"id":"PACKET_ID","followup":"opted_in"}` or use `declined`. An absent row means consent is unknown.
- An independent reviewer compares the actual feedback with the applicable rule, including its scope, reason and proposed next step, before seeing sender answers. Record `{"id":"PACKET_ID","accuracy":"inaccurate"}`. Other choices are `accurate` and `unclear`. Missing reviews count as `unreviewed`. The command aggregates the supplied assessments.
- Ask the sender “Did you understand the reason and next step?” and “Did you accomplish your original goal?” A response can be `{"id":"PACKET_ID","understanding":"yes","goal":"still_blocked"}`. Understanding accepts `yes`, `no` or `unclear`. Goal accepts `achieved`, `partly_achieved`, `still_blocked`, `stopped` or `unclear`. Either answer can be omitted. If neither was answered, leave the entire row out.

The report counts distinct responding cases, missing answers for each question and observed combinations. A sender can understand inaccurate guidance and remain blocked. A successful retry supplies neither sender answer. The summary describes the consenting cases; estimating a feedback change’s effect requires a comparison.
