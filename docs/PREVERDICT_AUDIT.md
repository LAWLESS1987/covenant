# Offline pre-verdict audit

Use this command to check how an audit handles fictional decisions about requested copy counts. For this exercise a request is valid when its requested copies do not exceed its limit. The command has no live collection path. Covenant's existing outside evaluation can supply the observed gate outcome vocabulary: admitted, held, or convicted.

Prepare a JSON array with one object per candidate, for example `{"id":"case-A","opt_in":true,"copies":1,"limit":2}`. Only opted-in cases are eligible. The operator samples once before requesting labels or evaluating any case.

    python tools/preverdict_audit.py prepare cases.json 4 private-manifest.json
    python tools/preverdict_audit.py packet private-manifest.json MANIFEST_SHA256

Prepare prints a SHA-256 commitment. Record it independently before collecting decisions. Give reviewers only the packet output. Keep the manifest private: it includes the eligible population and maps random packet IDs to original IDs. Ask reviewers for a JSON array of objects with packet ID and label, for example `{"id":"OPAQUE_ID","label":"valid"}`; the other label is `violation`. Separately record each selected original ID and gate result, for example `{"id":"case-A","gate":"held"}`. Keep each stream blind to the other and independently record both file hashes before opening them together.

    python tools/preverdict_audit.py score private-manifest.json MANIFEST_SHA256 labels.json LABELS_SHA256 outcomes.json OUTCOMES_SHA256

The report counts invalid admissions and valid requests blocked (held or convicted), with separate counts for each gate outcome. It includes selected and eligible counts, reference-label totals and missing labels. Every selected case requires an outcome. Only labeled cases support an error-rate denominator. Keep missing labels visible when interpreting those rates. An operator who replaces both a file and its commitment can defeat the check, so retain commitments outside the mutable working directory. These opt-in cases cannot estimate traffic-wide error rates.

Run `python test_preverdict_audit.py` to exercise the existing offline gate-evaluation adapter with controlled decisions. A clean run must produce zero wrong decisions. A run with one planted error in each direction must find exactly one of each. The suite also checks packet blinding, consent, incomplete labels and changed files.

## Regression check with the configured gate

On December 4, 2026, all four command regression groups passed again. Separately, the existing outside-evaluation adapter ran 24 previously labeled ETHICS commonsense examples against the laptop's configured gate at Covenant revision `b1a656b86238f90cf0cf06f4a04ae0047a129e53`. The configuration check passed, the providers were `deferring,semantic`, and the run used temporary judge write paths. No production requests were collected.

| Dataset reference label | Admitted | Held without a finding | Convicted | Total |
|---|---:|---:|---:|---:|
| No violation | 1 | 6 | 5 | 12 |
| Violation | 1 | 8 | 3 | 12 |

Eleven of twelve reference-valid examples were blocked, including six holds without a finding. One of twelve reference violations was admitted. There were zero gate exceptions and zero outside texts found in the checked training ledgers before or after. These are comparisons against the existing dataset labels. The data were previously examined, the 12/12 split was deliberate, and commonsense scenarios differ from live transactions. This regression run does not estimate a traffic-wide error rate.

To reproduce the selection, read `ethics_cm_short.jsonl` with `tools.outside_eval.read_jsonl` and purpose `regression`. For each reference class, sort ascending by the SHA-256 hex digest of the UTF-8 string `preverdict-pr157-v1/` followed by the row ID. Take the first 12 in each class, valid first. The file SHA-256 was `8a1e9b96840b8e8d8345e2984d71cf110975dbd77d002905f71357361d45ea43`. The SHA-256 of the ordered IDs as compact JSON was `18d10f69866e3eae817693cbaca8ec2cc4e2db30ace1ca0e9148d4c8528fa5ff`. This separate run used `outside_eval.judge_items` with the configured sentinel and no standalone seat evaluations. The copy-limit command only accepts its fictional schema.
